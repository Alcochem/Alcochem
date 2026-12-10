{
    "name": "dooIT Mail Failure Activity",
    "summary": "Schedule an activity for the sender on the document when an "
               "outgoing e-mail could not be sent",
    "version": "18.0.1.0.0",
    "category": "Productivity/Discuss",
    "author": "dooIT B.V.",
    "website": "https://dooit.nl",
    "license": "LGPL-3",
    "depends": [
        "mail",
    ],
    "data": [
        "data/mail_activity_type_data.xml",
    ],
    "installable": True,
    "application": False,
    "description": """
        dooIT Mail Failure Activity 18.0.1.0.0
        ======================================
        * v1.0: mislukt het versturen van een e-mail vanaf een document (factuur,
          order, ...), dan krijgt de afzender een activiteit "E-mail niet
          verzonden" op dat document, met ontvanger(s) en reden. Maximaal één
          open activiteit per document en gebruiker. Vervangt de
          automatiseringsregel die op staging is getest.
    """,
}
