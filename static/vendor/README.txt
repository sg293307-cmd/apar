Self-hosted front-end dependencies
==================================

These files are checked in so the portal renders correctly on an isolated
campus network and never sends staff or feedback-visitor IPs to a public CDN.

  bootstrap.min.css / bootstrap.bundle.min.js   5.3.3   MIT
  htmx.min.js                                  1.9.12  BSD 2-Clause
  chart.umd.min.js                             4.4.3   MIT

Sources:
  https://getbootstrap.com/docs/5.3/
  https://htmx.org/
  https://www.chartjs.org/

Upgrade by downloading the same filenames from the official distribution,
then re-run `python manage.py collectstatic --noinput`.

Fonts in ../fonts/ are Space Grotesk and Inter under the SIL Open Font
License 1.1. The licence texts are stored alongside the font files
(OFL-SpaceGrotesk.txt and OFL-Inter.txt).
