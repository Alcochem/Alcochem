# d1_mail_failure_activity — Activiteit bij mislukte e-mail (Odoo 18)

Mislukt het versturen van een e-mail vanaf een document (factuur, order, offerte,
...), dan krijgt de afzender direct een activiteit **"E-mail niet verzonden"** op
dat document. De activiteit staat rechtsboven bij de activiteiten en op het
document zelf, met onderwerp, afzender, ontvanger(s) en de reden van de fout.

## Aanleiding

Alcochem (december 2026): facturen vanuit arm@alcochem.com werden ruim een week
niet verstuurd omdat de Outlook-koppeling (OAuth) verlopen was. Odoo toont dan
alleen een rood envelopje in de chatter, dat gebruikers vaak missen.

## Werking

* Na elke verzendpoging roept Odoo `mail.mail._postprocess_sent_message()` aan
  met de definitieve uitkomst. Is er een `failure_type` (SMTP-/verbindingsfout,
  ongeldig of ontbrekend adres, onbekende fout), dan plant de module een
  activiteit van het type **E-mail niet verzonden**
  (`d1_mail_activity_type_mail_failure`, rood, envelop-pictogram).
* **Voor wie:** de interne gebruiker van de auteur van het bericht; anders de
  maker van het bericht; anders de verantwoordelijke op het document (`user_id`,
  `invoice_user_id`). OdooBot, portalgebruikers en gearchiveerde gebruikers
  krijgen nooit een activiteit.
* **Maximaal één open activiteit** per document en gebruiker. Is die afgerond,
  dan geeft een nieuwe fout weer een nieuwe activiteit.
* De tekst staat in de taal van de ontvanger (Nederlands of Engels).
* Alleen documenten met activiteiten (`mail.activity.mixin`). Meldingen
  "je bent toegewezen aan ..." worden overgeslagen.
* Een fout in deze module wordt gelogd en stopt nooit het verzenden van mail
  (eigen savepoint per mail).
* Oude mislukte mails krijgen géén activiteit; pas als iemand zo'n mail opnieuw
  verstuurt en het weer mislukt.

## Waarom een module en geen automatiseringsregel

Een eerste versie als automatiseringsregel (op staging getest) moest de echte fout
herkennen aan een tekst: Odoo zet `mail.mail` en `mail.notification` vlak vóór
het verzenden al tijdelijk op *exception* ("Error without exception..."). Die
tekst is vertaald en kan per Odoo-versie wijzigen. De module haakt in op de vaste
afhandeling na het verzenden en heeft dat probleem niet; tests bewaken de werking
bij updates.

## Gebruik

Niets in te stellen. Naam, pictogram en kleur van het activiteitstype zijn aan te
passen via Instellingen → Technisch → Activiteitstypen (`noupdate`).

## Bekende beperkingen

* Bounces (mail wordt geaccepteerd maar later teruggestuurd) vallen buiten deze
  module; die komen binnen als bounce-bericht.
* Mails zonder document (bijv. losse mails uit de wachtrij) geven geen activiteit.

## Afwijkingen van de dooIT-richtlijnen

* Geen `security/ir.model.access.csv`: de module voegt geen modellen toe.
* `sudo()` bij het aanmaken van de activiteit: mails worden vaak door de
  mailwachtrij (OdooBot) of door een gebruiker zonder rechten op andermans
  activiteiten verstuurd; de melding moet er dan toch komen.

## Technisch

* `mail.mail._postprocess_sent_message` (override, vóór `super()` omdat super de
  mail kan verwijderen).
* Tests: `--test-tags=d1_mail_failure_activity`.

Contact: dooIT B.V.
