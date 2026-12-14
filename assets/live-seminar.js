/* Live-Seminar: Terminmodus, Herkunft und Anmeldung ueber MailerLite.
   Keine Cookies, kein Speicher im Browser. Zaehlung nur mit Plausible:
   live_seminar_form_submit feuert erst, wenn MailerLite die Eintragung
   angenommen hat, nie beim blossen Klick. */
(function () {
  'use strict';

  var FASSUNG_ZUSTIMMUNG = 'Live-Seminar Infos und Einladungen, Checkbox Fassung 13.12.2026, ';
  var EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

  // 1. Modus: nach Beginn eines geplanten Termins auf die Einladungsliste umschalten
  var termin = null;
  try {
    var block = document.getElementById('ls-termin');
    if (block) termin = JSON.parse(block.textContent);
  } catch (e) { termin = null; }

  var modus = document.body.getAttribute('data-modus') || 'einladungsliste';
  if (termin && termin.status === 'geplant' && Date.now() >= Date.parse(termin.start)) {
    modus = 'einladungsliste';
    document.body.setAttribute('data-modus', modus);
  }

  var form = document.getElementById('ls-form');
  if (!form) return;

  // 2. Herkunft: utm_source aus der Adresse, sonst grob aus dem Referrer
  function herkunft() {
    // Gespeichert wird Quelle und Medium, etwa "instagram.organic_social"
    // oder spaeter "instagram.paid_social". So bleiben bezahlte und
    // organische Besuche in MailerLite getrennt.
    var p = new URLSearchParams(window.location.search);
    var sauber = function (v) { return (v || '').toLowerCase().replace(/[^a-z0-9_]/g, '').slice(0, 30); };
    var q = sauber(p.get('utm_source'));
    if (q) {
      var m = sauber(p.get('utm_medium'));
      return m ? q + '.' + m : q;
    }
    var r = '';
    try { r = document.referrer ? new URL(document.referrer).hostname : ''; } catch (e) { r = ''; }
    if (!r) return 'direkt';
    if (r.indexOf('instagram') > -1) return 'instagram';
    if (r.indexOf('linkedin') > -1 || r === 'lnkd.in') return 'linkedin';
    if (r.indexOf('light-creators') > -1) return 'light_creators';
    if (r.indexOf('davidliebnau.com') > -1) return 'davidliebnau';
    if (r.indexOf('google') > -1 || r.indexOf('bing') > -1 || r.indexOf('duckduckgo') > -1 || r.indexOf('ecosia') > -1) return 'suche';
    return 'sonstige';
  }

  var feldTermin = form.querySelector('[name="fields[seminar_termin]"]');
  var feldQuelle = form.querySelector('[name="fields[seminar_quelle]"]');
  if (feldTermin) feldTermin.value = (modus === 'geplant' && termin) ? termin.id : 'einladungsliste';
  if (feldQuelle) feldQuelle.value = herkunft();

  // 3. Anmeldung
  var email = document.getElementById('ls-email');
  var name = document.getElementById('ls-name');
  var zustimmung = document.getElementById('ls-zustimmung');
  var knopf = document.getElementById('ls-senden');
  var fehlerEmail = document.getElementById('ls-fehler-email');
  var fehlerZustimmung = document.getElementById('ls-fehler-zustimmung');
  var fehlerSenden = document.getElementById('ls-fehler-senden');
  var bereich = document.getElementById('ls-formularbereich');
  var gesendet = document.getElementById('ls-gesendet');
  var sendet = false;

  function zeige(el, an) { if (el) el.hidden = !an; }

  form.addEventListener('submit', function (ev) {
    ev.preventDefault();
    if (sendet) return;
    var ok = true;
    var adresse = email.value.trim();
    if (!EMAIL_RE.test(adresse)) {
      ok = false; email.setAttribute('aria-invalid', 'true'); zeige(fehlerEmail, true);
    } else {
      email.removeAttribute('aria-invalid'); zeige(fehlerEmail, false);
    }
    if (!zustimmung.checked) { ok = false; zeige(fehlerZustimmung, true); } else { zeige(fehlerZustimmung, false); }
    zeige(fehlerSenden, false);
    if (!ok) { (EMAIL_RE.test(adresse) ? zustimmung : email).focus(); return; }

    if (form.action.indexOf('platzhalter') > -1) {
      console.warn('Live-Seminar: MailerLite-Formular ist noch nicht eingetragen (tools/live_seminar.py).');
      zeige(fehlerSenden, true);
      return;
    }

    sendet = true;
    knopf.disabled = true;
    var daten = new URLSearchParams();
    daten.set('fields[email]', adresse);
    daten.set('fields[name]', name.value.trim());
    daten.set('fields[seminar_termin]', feldTermin ? feldTermin.value : '');
    daten.set('fields[seminar_quelle]', feldQuelle ? feldQuelle.value : '');
    daten.set('fields[seminar_zustimmung]', FASSUNG_ZUSTIMMUNG + new Date().toISOString());
    daten.set('ml-submit', '1');
    daten.set('anticsrf', 'true');

    fetch(form.action, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: daten.toString()
    }).then(function (res) {
      return res.ok ? res.json().catch(function () { return null; }) : null;
    }).then(function (json) {
      if (json && json.success === true) {
        zeige(bereich, false);
        zeige(gesendet, true);
        gesendet.focus();
        if (typeof window.plausible === 'function') window.plausible('live_seminar_form_submit');
      } else {
        throw new Error('abgelehnt');
      }
    }).catch(function () {
      sendet = false;
      knopf.disabled = false;
      zeige(fehlerSenden, true);
    });
  });
})();
