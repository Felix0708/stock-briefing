import json
import tempfile
import unittest
from pathlib import Path

from pipeline.holdings import dedupe_market_targets
from pipeline.publish import publish


class PublicBriefingPrivacyTest(unittest.TestCase):
    def test_opt_in_filter_is_anonymous_and_private_targets_remain_available(self):
        rows = [
            {"user_id": "opted", "stock_name": "삼성전자", "stock_code": "005930", "market": "KR"},
            {"user_id": "opted", "stock_name": "삼성전자", "stock_code": "005930", "market": "KR", "broker": "KIWOOM"},
            {"user_id": "opted", "stock_name": "삼성전자", "stock_code": "005930", "market": "KR", "broker": "KIS"},
            {"user_id": "private", "stock_name": "현대차", "stock_code": "005380", "market": "KR"},
        ]

        self.assertEqual(
            dedupe_market_targets(rows, {"opted"}),
            [{"name": "삼성전자", "market": "KR", "code": "005930"}],
        )
        self.assertEqual(len(dedupe_market_targets(rows)), 2)

    def test_public_json_allowlist_and_important_links(self):
        sections = [{
            "company": "삼성전자",
            "market": "KR",
            "summary_html": "<p>중요 요약</p>",
            "user_id": "must-not-leak",
            "quantity": 10,
            "avg_price": 50000,
            "account_type": "live",
            "broker": "KIWOOM",
            "filings": [{
                "report_nm": "유상증자결정",
                "rcept_no": "1",
                "rcept_dt": "20260902",
                "url": "https://dart.fss.or.kr/example",
                "user_name": "must-not-leak",
            }],
        }]

        with tempfile.TemporaryDirectory() as directory:
            path = publish(sections, {("KR", "삼성전자")}, base_dir=Path(directory))
            payload = json.loads(path.read_text(encoding="utf-8"))

        serialized = json.dumps(payload, ensure_ascii=False)
        for forbidden in ("user_id", "user_name", "quantity", "avg_price", "account_type", "broker", "KIWOOM", "must-not-leak"):
            self.assertNotIn(forbidden, serialized)
        self.assertEqual(payload["important_sections"][0]["filings"][0]["url"], "https://dart.fss.or.kr/example")
        self.assertEqual(payload["important_sections"][0]["summary_html"], "<p>중요 요약</p>")

    def test_non_opt_in_section_is_not_written(self):
        sections = [
            {"company": "공개", "market": "KR", "summary_html": "public", "filings": []},
            {"company": "비공개", "market": "KR", "summary_html": "private", "filings": []},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = publish(sections, {("KR", "공개")}, base_dir=Path(directory))
            payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([row["company"] for row in payload["sections"]], ["공개"])
        self.assertNotIn("private", json.dumps(payload, ensure_ascii=False))

    def test_us_and_jp_important_sections_exclude_form4(self):
        sections = [
            {
                "company": "Example US",
                "market": "US",
                "summary_html": "<p>US 요약</p>",
                "filings": [
                    {"report_nm": "내부자 매도 (Form 4)", "rcept_no": "1", "rcept_dt": "20261226", "url": "https://www.sec.gov/example-form4"},
                    {"report_nm": "수시보고 (8-K)", "rcept_no": "2", "rcept_dt": "20261226", "url": "https://www.sec.gov/example-8k"},
                    {"report_nm": "연차보고서 (10-K)", "rcept_no": "3", "rcept_dt": "20261226", "url": "https://www.sec.gov/example-10k"},
                ],
            },
            {
                "company": "Form4 Only",
                "market": "US",
                "summary_html": "<p>내부자만</p>",
                "filings": [
                    {"report_nm": "내부자 매도 (Form 4)", "rcept_no": "4", "rcept_dt": "20261226", "url": "https://www.sec.gov/example-form4-only"},
                ],
            },
            {
                "company": "Example JP",
                "market": "JP",
                "summary_html": "<p>JP 요약</p>",
                "filings": [
                    {"report_nm": "임시보고서", "rcept_no": "5", "rcept_dt": "20261226", "url": "https://disclosure2.edinet-fsa.go.jp/example"},
                ],
            },
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = publish(sections, {("US", "Example US"), ("US", "Form4 Only"), ("JP", "Example JP")}, base_dir=Path(directory))
            payload = json.loads(path.read_text(encoding="utf-8"))
        important = {row["company"]: [f["report_nm"] for f in row["filings"]] for row in payload["important_sections"]}
        self.assertEqual(important, {
            "Example US": ["수시보고 (8-K)", "연차보고서 (10-K)"],
            "Example JP": ["임시보고서"],
        })


if __name__ == "__main__":
    unittest.main()
