"""Verify the exact MIME QQ Mail will receive, without sending to an external mailbox."""
from email import policy
from email.parser import BytesParser
import os
from unittest import TestCase, main, mock

import push_email


class DigestTest(TestCase):
    def test_one_envelope_for_multiple_authors_and_safe_html(self):
        event = {"repository":{"full_name":"example/reader"}, "before":"0"*40,"after":"a"*40,
                 "commits":[{"id":"b"*40,"author":{"name":"TeamE"},"message":"First fix\ndetails"},
                            {"id":"a"*40,"author":{"name":"Teamark"},"message":"Read <chapter>"}]}
        message = push_email.render(event,"failure","123","sender@example.org","reader@example.org")
        parsed = BytesParser(policy=policy.default).parsebytes(message.as_bytes())
        self.assertEqual(str(parsed["To"]),"reader@example.org")
        self.assertEqual(str(parsed["Subject"]), "哦鲸鲸 🐳 本次有 2 项阅读器更新")
        body = parsed.get_body(preferencelist=("html",)).get_content()
        for term in ("TeamE","Teamark","&lt;chapter&gt;","失败","/actions/runs/123","cid:reader-whale"):
            self.assertIn(term,body)
        self.assertIn("First fix",parsed.get_body(preferencelist=("plain",)).get_content())
        self.assertTrue(any(part.get_content_type()=="image/png" for part in parsed.walk()))

    def test_missing_credentials_never_attempt_delivery(self):
        with mock.patch.dict(os.environ,{},clear=True), mock.patch.object(push_email.smtplib,"SMTP_SSL") as smtp:
            push_email.main()
            smtp.assert_not_called()


if __name__=="__main__":
    main()
