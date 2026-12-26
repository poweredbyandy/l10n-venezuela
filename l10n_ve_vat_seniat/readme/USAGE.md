1.  Install `l10n_ve_vat_seniat`.
2.  Open a Venezuelan contact with a RIF in the VAT field.
3.  Use the refresh button next to the VAT field to open the lookup
    wizard.
4.  Type the code shown in the captcha image and press *Consultar*.
5.  Use the share button to open the SENIAT consultation page in a new
    browser tab.

A successful query updates the commercial partner name, taxpayer type
and withholding type when the SENIAT data can be mapped. The captcha
token is consumed by each successful lookup, so every query needs a new
code; failed lookups (RIF not found) can reuse the same code while it
has not expired.
