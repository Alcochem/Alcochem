import logging

from markupsafe import Markup

from odoo import models

_logger = logging.getLogger(__name__)


class MailMail(models.Model):
    _inherit = "mail.mail"

    # ------------------------------------------------------------
    # OVERRIDES
    # ------------------------------------------------------------

    def _postprocess_sent_message(self, success_pids, failure_reason=False, failure_type=None):
        """Schedule a "mail not sent" activity when sending failed.

        Odoo calls this method after every send attempt with the final outcome:
        ``failure_type`` is only set when (part of) the mail could not be sent.
        The transient 'exception' state that ``_send`` writes just before
        sending is therefore never seen here.

        The activity is created before ``super()``, because super may unlink
        the mail (auto_delete with invalid/missing recipients).
        """
        if failure_type:
            self._d1_schedule_failure_activities(success_pids, failure_reason, failure_type)
        return super()._postprocess_sent_message(
            success_pids, failure_reason=failure_reason, failure_type=failure_type)

    # ------------------------------------------------------------
    # PRIVATE HELPERS
    # ------------------------------------------------------------

    def _d1_schedule_failure_activities(self, success_pids, failure_reason, failure_type):
        """Create the failure activity per mail; never break the mail queue.

        Runs inside the try-block of ``mail.mail._send``: an error here would
        otherwise mark a mail as failed or abort the batch. Each mail gets its
        own savepoint and errors are only logged.
        """
        for mail in self:
            try:
                with self.env.cr.savepoint():
                    mail._d1_schedule_failure_activity(success_pids, failure_reason, failure_type)
            except Exception:
                _logger.exception(
                    "d1_mail_failure_activity: could not schedule activity for mail.mail %s", mail.id)

    def _d1_schedule_failure_activity(self, success_pids, failure_reason, failure_type):
        """Schedule one activity on the document of this mail for the sender.

        :return: the created mail.activity, or an empty recordset when nothing
            was scheduled (no document, no suitable user, or an open activity
            of this type already exists for that document and user).
        """
        self.ensure_one()
        Activity = self.env["mail.activity"]
        activity_type = self.env.ref(
            "d1_mail_failure_activity.d1_mail_activity_type_mail_failure", raise_if_not_found=False)
        if not activity_type or not self.model or not self.res_id or self.model not in self.env:
            return Activity
        # Assignment notifications ("you have been assigned to ...") are not worth
        # an activity, and skipping them avoids loops when that mail fails too.
        if self.message_type == "user_notification":
            return Activity
        if not self.env["ir.model"]._get(self.model).is_mail_activity:
            return Activity

        # sudo: this is a system notification. Mails are often sent by the mail
        # queue cron (OdooBot) or by a user without rights on other users'
        # activities; the activity must be created regardless.
        record = self.env[self.model].sudo().browse(self.res_id).exists()
        if not record:
            return Activity
        user = self._d1_get_failure_activity_user(record)
        if not user:
            return Activity

        if Activity.sudo().search_count([
            ("res_model", "=", self.model),
            ("res_id", "=", record.id),
            ("user_id", "=", user.id),
            ("activity_type_id", "=", activity_type.id),
        ], limit=1):
            return Activity

        note = self._d1_get_failure_activity_note(user, success_pids, failure_reason, failure_type)
        return record.activity_schedule(
            activity_type_id=activity_type.id,
            user_id=user.id,
            note=note,
        )

    def _d1_get_failure_activity_user(self, record):
        """Return the internal user who should get the activity.

        Order: internal user of the message author, creator of the message,
        responsible user on the document (``user_id`` / ``invoice_user_id``).
        OdooBot, portal users and archived users are skipped.
        """
        self.ensure_one()
        root = self.env.ref("base.user_root")

        def is_valid(user):
            return bool(user) and user != root and not user.share and user.active

        candidates = [
            self.author_id.user_ids.filtered(is_valid)[:1],
            self.mail_message_id.create_uid,
        ]
        for field_name in ("user_id", "invoice_user_id"):
            field = record._fields.get(field_name)
            if field and field.type == "many2one" and field.comodel_name == "res.users":
                candidates.append(record[field_name])
        return next((user for user in candidates if is_valid(user)), self.env["res.users"])

    def _d1_get_failure_activity_note(self, user, success_pids, failure_reason, failure_type):
        """Build the activity note in the language of ``user``."""
        self.ensure_one()
        env = self.with_context(lang=user.lang or self.env.lang).env

        failed_partners = self.recipient_ids.filtered(lambda p: p.id not in success_pids)
        recipients = [partner.email or partner.name for partner in failed_partners]
        if self.state == "exception" and self.email_to:
            recipients.insert(0, self.email_to)

        types = dict(self._fields["failure_type"]._description_selection(env))
        # For SMTP connection errors Odoo does not pass the reason, but has
        # written it on the mail. In the other cases mail.failure_reason may
        # still hold Odoo's transient "Error without exception" text.
        detail = failure_reason or (self.failure_reason if failure_type == "mail_smtp" else False)
        reason = " - ".join(part for part in (types.get(failure_type), (detail or "").strip()[:300]) if part)

        subject = self.subject or self.record_name or ""
        return Markup("<p>%s</p><p>%s<br/>%s<br/>%s</p><p>%s</p>") % (
            env._("The e-mail \"%(subject)s\" was not sent.", subject=subject),
            env._("Sender: %(sender)s", sender=self.email_from or ""),
            env._("Recipient(s): %(recipients)s", recipients=", ".join(recipients)),
            env._("Reason: %(reason)s", reason=reason),
            env._("Check the mailbox connection or the e-mail address and resend the "
                  "e-mail via the red envelope in the chatter."),
        )
