import csv
from datetime import date
import io
from pathlib import Path
import unittest

from mic_ref_check import InputError, check_bytes, format_finding, fourth_monday, is_valid_lei, next_fourth_monday
from mic_ref_check.cli import main
from mic_ref_check.parser import HEADER


def csv_bytes(rows):
    stream = io.StringIO(newline='')
    csv.writer(stream, lineterminator='\n').writerows(rows)
    return stream.getvalue().encode()


def row(mic='QQ0A', op='QQ0A', typ='OPRT', status='ACTIVE', country='US', creation='20200127', update='20261123', validation='', expiry='', category='', lei=''):
    return [mic, op, typ, 'Synthetic venue', '', lei, category, '', country, '', '', status, creation, update, validation, expiry, '']


def registry(*rows): return csv_bytes([HEADER, *(rows or (row(),))])
def trades(*rows): return csv_bytes([['row_id', 'trade_date', 'mic', 'operating_mic', 'country'], *rows])
def trade(day='2026-11-23', mic='QQ0A', op='', country=''): return ['t1', day, mic, op, country]
def rules(reg, tr=None): return [f.rule for f in check_bytes(reg, tr if tr is not None else trades())]


class Tests(unittest.TestCase):
    def cli(self, args, reg=None, tr=None):
        out, err = io.StringIO(), io.StringIO()
        def reader(path):
            if path == Path('r'): return reg if reg is not None else registry()
            if path == Path('t'): return tr if tr is not None else trades()
            raise OSError('unreadable\nfile')
        code = main(args, stdout=out, stderr=err, read_bytes=reader)
        return code, out.getvalue(), err.getvalue()

    def test_cli_help_exits_zero(self):
        code, out, err = self.cli(['-h'])
        self.assertEqual((code, err), (0, '')); self.assertIn('usage:', out)

    def test_cli_missing_registry_option_exits_two(self):
        code, out, err = self.cli(['t']); self.assertEqual((code, out), (2, '')); self.assertEqual(len(err.splitlines()), 1)

    def test_cli_missing_trades_argument_exits_two(self):
        code, out, err = self.cli(['--registry', 'r']); self.assertEqual((code, out), (2, '')); self.assertEqual(len(err.splitlines()), 1)

    def test_cli_unknown_flag_exits_two(self):
        for flag in ('--unknown', '--reg'):
            code, out, err = self.cli(['--registry', 'r', 't', flag]); self.assertEqual((code, out, len(err.splitlines())), (2, '', 1))

    def test_cli_unreadable_file_exits_two(self):
        code, out, err = self.cli(['--registry', 'missing', 't']); self.assertEqual((code, out, len(err.splitlines())), (2, '', 1))

    def test_utf8_bom_accepted_on_registry_and_trades(self):
        self.assertEqual(self.cli(['--registry', 'r', 't'], b'\xef\xbb\xbf'+registry(), b'\xef\xbb\xbf'+trades())[0], 0)

    def test_non_utf8_bytes_rejected_exit_two(self):
        for reg, tr in ((b'\xff\xfe', trades()), (registry(), b'\xff\xfe')):
            code, out, err = self.cli(['--registry', 'r', 't'], reg, tr); self.assertEqual((code, out, len(err.splitlines())), (2, '', 1))

    def test_nul_byte_rejected_exit_two(self):
        for reg, tr in ((registry()+b'\x00', trades()), (registry(), trades()+b'\x00')):
            code, out, err = self.cli(['--registry', 'r', 't'], reg, tr); self.assertEqual((code, out, len(err.splitlines())), (2, '', 1))

    def test_registry_header_and_row_structure_errors_exit_two(self):
        for raw in (b'', csv_bytes([HEADER[:-1], row()]), csv_bytes([HEADER]), csv_bytes([HEADER, row()[:-1]])):
            with self.assertRaises(InputError): check_bytes(raw, trades())
            self.assertEqual(self.cli(['--registry', 'r', 't'], raw, trades())[0], 2)

    def test_trades_header_and_row_structure_errors_exit_two(self):
        cases = [b'', b'row_id,row_id,trade_date,mic\n', b'row_id,mic\n', b'row_id,trade_date,mic,oper_mic\n', b'row_id,trade_date,mic\nx,2026-01-01\n', b'row_id,trade_date,mic\nx,2026-01-01,"a\tb"\n', b'row_id,trade_date,mic\n!,2026-01-01,QQ0A\n']
        cases += [csv_bytes([['row_id','trade_date','mic'], ['x', day, 'QQ0A']]) for day in ('2026-02-30','20261123','2026-W48-1','٢٠٢٦-11-23')]
        for raw in cases:
            self.assertEqual(self.cli(['--registry', 'r', 't'], registry(), raw)[0], 2)

    def test_trades_reordered_headers_and_blank_optional_cells(self):
        raw = csv_bytes([['mic','trade_date','row_id','country','operating_mic'],['QQ0A','2026-11-23','t1','','']]); self.assertEqual(check_bytes(registry(), raw), [])

    def test_registry_format_rules_mic_opmic_type_status_country(self):
        for bad in (row('bad','bad2','BADT','HOLD','U1'), row('qq0a','QQ0A ','oprt','active','éS'), row('QQ٠A','QQ٠A',country='us')):
            found = rules(registry(bad)); self.assertIn('invalid-mic', found); self.assertIn('invalid-operating-mic', found); self.assertIn('invalid-country', found)
        self.assertTrue({'invalid-type','invalid-status'} <= set(rules(registry(row(typ='BADT', status='HOLD')))))

    def test_registry_date_parsing_and_date_order(self):
        self.assertEqual(rules(registry(row(creation='', update='20260229', validation='٢٠٢٦٠١٠١', expiry='20260229'))).count('invalid-date'), 4)
        self.assertNotIn('invalid-date', rules(registry(row(update=''))))
        self.assertEqual(rules(registry(row(creation='20250127', update='20240122', expiry='20241223', status='EXPIRED'))).count('date-order'), 2)

    def test_registry_category_allowlist_all_sixteen(self):
        for category in ('APPA','ARMS','ATSS','CASP','CTPS','DCMS','IDQS','MLTF','NSPD','OTFS','OTHR','RMKT','RMOS','SEFS','SINT','TRFS',''):
            self.assertNotIn('invalid-category', rules(registry(row(category=category))))
        self.assertIn('invalid-category', rules(registry(row(category='XXXX'))))

    def test_lei_iso17442_mod97_and_check_digit_bounds(self):
        for lei in ('549300SYNTH000000115','549300SYNTH000000212','549300SYNTH000000309','549300SYNTH000000406'):
            self.assertTrue(is_valid_lei(lei)); self.assertNotIn('invalid-lei', rules(registry(row(lei=lei))))
        for lei in ('bad','549300SYNTH000000110','549300SYNTH000000600','549300SYNTH000003801','549300SYNTH000007099'):
            self.assertFalse(is_valid_lei(lei)); self.assertIn('invalid-lei', rules(registry(row(lei=lei))))
        for digits in ('97','98','02'):
            lei = next('549300SYNTH'+f'{n:07d}'+digits for n in range(1000) if is_valid_lei('549300SYNTH'+f'{n:07d}'+digits))
            self.assertTrue(is_valid_lei(lei))
        self.assertNotIn('invalid-lei', rules(registry(row())))

    def test_registry_duplicates_oprt_self_and_expiry_status_rules(self):
        reg = registry(row(), row(country='GB'), row('QQ0B','QQ0A',expiry='bad'), row('QQ0C','QQ0C',status='EXPIRED'), row('QQ0D','QQ0D',status='UPDATED',expiry='bad'), row('QQ0E','QQ0E',status='HOLD'))
        found = rules(reg, trades(trade(country='US')))
        for rule in ('duplicate-mic','oprt-operating-mic-mismatch','missing-expiry-date','unexpected-expiry-date'): self.assertIn(rule, found)
        self.assertEqual(found.count('unexpected-expiry-date'), 2); self.assertNotIn('country-mismatch', found)

    def test_parent_chain_missing_parent_always_error(self):
        found = check_bytes(registry(row('QQ0B','ZZ8Z','SGMT'), row('QQ0C','ZZ8Z','SGMT','EXPIRED',expiry='20250623')), trades())
        self.assertEqual([f.severity for f in found if f.rule == 'missing-parent'], ['error','error'])

    def test_parent_chain_active_vs_expired_legacy_parent(self):
        reg = registry(row(), row('QQ0B','QQ0A','SGMT'), row('QQ0C','QQ0B','SGMT',country='GB'), row('QQ0D','QQ0B','SGMT','EXPIRED',country='GB',expiry='20250623'), row('QQ0E','QQ0E','SGMT','UPDATED'))
        found = rules(reg); self.assertEqual(found.count('parent-not-oprt'), 2); self.assertIn('parent-country-mismatch', found); self.assertEqual(found.count('legacy-parent'), 2)

    def test_trade_unknown_mic_case_sensitive(self):
        self.assertEqual(rules(registry(), trades(trade(mic='ZZ0Z'), trade(mic='qq0a'))), ['unknown-mic','unknown-mic'])

    def test_trade_not_yet_effective_boundary(self):
        self.assertEqual(rules(registry(), trades(trade('2020-01-26'), trade('2020-01-27'))), ['not-yet-effective'])

    def test_trade_off_cycle_expiry_and_expiry_day_warning(self):
        reg = registry(row(status='EXPIRED',expiry='20260724'))
        self.assertEqual(rules(reg,trades(trade('2026-07-23'),trade('2026-07-24'),trade('2026-07-25'))), ['expiry-day','expired-mic'])
        self.assertEqual(self.cli(['--registry','r','t'], reg, trades(trade('2026-07-24')))[0], 0)
        self.assertEqual(self.cli(['--registry','r','t'], reg, trades(trade('2026-07-25')))[0], 1)

    def test_trade_optional_operating_mic_and_country_mismatches(self):
        self.assertEqual(rules(registry(), trades(trade(op='ZZ9A',country='GB'),trade())), ['operating-mic-mismatch','country-mismatch'])
        self.assertEqual(rules(registry(), csv_bytes([['row_id','trade_date','mic'],['t','2026-11-23','QQ0A']])), [])

    def test_fourth_monday_named_dates_and_boundaries(self):
        for source, expected in [((2026,11,23),(2026,12,28)),((2026,10,26),(2026,11,23)),((2026,12,28),(2027,1,25)),((2026,11,10),(2026,11,23)),((2026,11,25),(2026,12,28))]: self.assertEqual(next_fourth_monday(date(*source)), date(*expected))

    def test_snapshot_staleness_on_known_and_unknown_mics(self):
        self.assertEqual(rules(registry(), trades(trade('2026-12-27'),trade('2026-12-28'),trade('2026-12-28','ZZ0Z'))), ['registry-may-be-superseded','unknown-mic','registry-may-be-superseded'])
        self.assertEqual(self.cli(['--registry','r','t'], registry(), trades(trade('2026-12-28')))[0], 0)
        last_monday = fourth_monday(9999, 12)
        before = (last_monday.toordinal() - 1)
        self.assertEqual(rules(registry(row(update=date.fromordinal(before).strftime('%Y%m%d'))), trades(trade(last_monday.isoformat()))), ['registry-may-be-superseded'])
        for update in (last_monday.strftime('%Y%m%d'), '99991231'):
            reg = registry(row(update=update))
            self.assertEqual(self.cli(['--registry','r','t'], reg, trades()), (0, '', ''))
            self.assertEqual(self.cli(['--registry','r','t'], reg, trades(trade('9999-12-31'))), (0, '', ''))

    def test_registry_without_any_last_update_date_skips_staleness(self):
        self.assertEqual(rules(registry(row(update='')), trades(trade('2027-01-01'))), [])

    def test_single_line_sanitization_with_newlines_in_registry_cells(self):
        for finding in check_bytes(registry(row('bad\n','bad\n',country='U\n')), trades()):
            self.assertNotIn('\n', format_finding(finding)); self.assertNotIn('\r', format_finding(finding))
