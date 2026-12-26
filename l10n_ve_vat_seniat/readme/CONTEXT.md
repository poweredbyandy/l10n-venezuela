Venezuelan contacts store a RIF that must match SENIAT records. Looking
up that data by hand on the SENIAT portal is slow and error-prone. The
SENIAT publishes the JSON API used by its new consultation portal, but
every taxpayer lookup is gated behind a captcha, so the lookup has to be
attended. This module opens a wizard that shows the captcha, validates
the code and maps the taxpayer data onto the contact fiscal fields.
