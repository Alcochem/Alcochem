import smtplib
from unittest.mock import patch

from odoo.addons.mail.tests.common import MailCommon, mail_new_test_user
from odoo.tests import tagged
from odoo.tools import mute_logger

from odoo.addons.d1_mail_failure_activity.models.mail_mail import MailMail


@tagged("post_install", "-at_install", "d1_mail_failure_activity")
class TestD1MailFailureActivity(MailCommon):
    """Mislukte e-mail -> activiteit voor de afzender op het document."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.activity_type = cls.env.ref(
            "d1_mail_failure_activity.d1_mail_activity_type_mail_failure")
        cls.sender = mail_new_test_user(
            cls.env, login="d1_mail_sender", name="D1 Sender",
            email="d1.sender@test.example.com",
            groups="base.group_user,base.group_partner_manager",
            notification_type="inbox")
        cls.customer = cls.env["res.partner"].create({
            "name": "D1 Customer", "email": "d1.customer@example.com"})
        # The document the e-mail is sent from; user_id = responsible user
        cls.document = cls.env["res.partner"].create({
            "name": "D1 Document", "user_id": cls.user_admin.id})

    # ------------------------------------------------------------
    # HELPERS
    # ------------------------------------------------------------

    def _post(self, as_odoobot=False, partner=None):
        """Post a comment that e-mails ``partner`` and flush the outgoing mails.

        The test environment itself runs as OdooBot (uid 1); otherwise the
        message is posted by ``self.sender``.
        """
        document = self.document if as_odoobot else self.document.with_user(self.sender)
        document.message_post(
            body="D1 test", subject="D1 Invoice",
            partner_ids=(partner or self.customer).ids,
            message_type="comment", subtype_xmlid="mail.mt_comment")
        self._new_mails.filtered(lambda m: m.state == "outgoing").send(raise_exception=False)

    def _failure_activities(self):
        return self.env["mail.activity"].search([
            ("res_model", "=", "res.partner"),
            ("res_id", "=", self.document.id),
            ("activity_type_id", "=", self.activity_type.id),
        ])

    def _break_smtp(self, message="535 5.7.3 Authentication unsuccessful"):
        def _connect(*args, **kwargs):
            raise smtplib.SMTPException(message)
        self.connect_mocked.side_effect = _connect

    # ------------------------------------------------------------
    # TESTS
    # ------------------------------------------------------------

    def test_sent_mail_no_activity(self):
        """A successfully sent mail must not create an activity."""
        with self.mock_mail_gateway():
            self._post()
        self.assertTrue(self._new_mails)
        self.assertFalse(self._failure_activities())

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_smtp_failure_creates_activity_for_sender(self):
        with self.mock_mail_gateway():
            self._break_smtp()
            self._post()
        activity = self._failure_activities()
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.sender)
        note = str(activity.note)
        self.assertIn("D1 Invoice", note)
        self.assertIn("d1.customer@example.com", note)
        self.assertIn("535 5.7.3 Authentication unsuccessful", note)

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_one_open_activity_per_document_and_user(self):
        with self.mock_mail_gateway():
            self._break_smtp()
            self._post()
            self._post()
        self.assertEqual(len(self._failure_activities()), 1)

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_new_activity_after_done(self):
        with self.mock_mail_gateway():
            self._break_smtp()
            self._post()
            self._failure_activities().action_feedback(feedback="Opnieuw verstuurd")
            self._post()
        self.assertEqual(len(self._failure_activities()), 1)

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_invalid_address_creates_activity(self):
        bad = self.env["res.partner"].create({"name": "D1 Bad", "email": "geen-geldig-adres"})
        with self.mock_mail_gateway():
            self._post(partner=bad)
        activity = self._failure_activities()
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.sender)

    @mute_logger("odoo.addons.mail.models.mail_mail")
    def test_odoobot_author_falls_back_to_responsible(self):
        """Mail sent by OdooBot (e.g. a cron) -> responsible user of the document."""
        with self.mock_mail_gateway():
            self._break_smtp()
            self._post(as_odoobot=True)
        activity = self._failure_activities()
        self.assertEqual(len(activity), 1)
        self.assertEqual(activity.user_id, self.user_admin)

    @mute_logger("odoo.addons.mail.models.mail_mail", "odoo.addons.d1_mail_failure_activity.models.mail_mail")
    def test_error_in_hook_does_not_break_sending(self):
        """A bug in this module must never stop Odoo from processing the mail."""
        with self.mock_mail_gateway(), \
                patch.object(MailMail, "_d1_schedule_failure_activity", side_effect=ValueError("boom")):
            self._break_smtp()
            self._post()
        mail = self._new_mails.filtered(lambda m: m.recipient_ids == self.customer)
        self.assertEqual(mail.state, "exception")
        notification = self.env["mail.notification"].search([
            ("mail_mail_id", "=", mail.id), ("res_partner_id", "=", self.customer.id)])
        self.assertEqual(notification.notification_status, "exception")
        self.assertEqual(notification.failure_type, "mail_smtp")
        self.assertFalse(self._failure_activities())
