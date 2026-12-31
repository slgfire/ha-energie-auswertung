/*
 * Energie-Auswertung – Frontend-Modul der Integration `energie_auswertung`
 *
 * Enthält:
 *   1. custom:energie-zeitstrahl-card   Anbieter, Preise und Dokumente pro Jahr
 *        entity: sensor.…_vertraege   # optional, sonst automatisch gefunden
 *        jahre: 6                     # optional
 *        title: …                     # optional
 *        ansicht: zeitstrahl | kacheln
 *   2. custom:energie-eingabe-card      Knopf + Formular für eine Aktion der Integration
 *        aktion: vertrag_eintragen    # Pflicht
 *        titel: …, icon: mdi:…        # optional
 *   3. custom:energie-vergleich-card    Angebot mit den eigenen Verträgen vergleichen
 *   4. Dashboard-Strategie              strategy: {type: custom:energie-auswertung}
 *
 * Entitäten werden über die Entity-Registry (Plattform + translation_key) gefunden,
 * nie über feste Entity-IDs. Kein Build-Schritt, keine externen Importe.
 */
const DOMAIN = "energie_auswertung";

const ESC = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/* ---------- Sprache: Deutsch, sonst Englisch ---------- */
let EN = false;
/** Sprache aus dem HA-Profil übernehmen (alles außer Deutsch → Englisch). */
function sprache(hass) {
  const l = (hass && ((hass.locale && hass.locale.language) || hass.language)) || "de";
  EN = !String(l).toLowerCase().startsWith("de");
}
const LOC = () => (EN ? "en-US" : "de-DE");
/** Übersetzen: deutscher Text ist der Schlüssel; {x} wird ersetzt. */
const t = (s, p = {}) => {
  let r = EN && EN_TEXTE[s] !== undefined ? EN_TEXTE[s] : s;
  for (const [k, v] of Object.entries(p)) r = r.split(`{${k}}`).join(String(v));
  return r;
};
/** Jinja-Filter für das Dezimalzeichen und Datumsformat je Sprache. */
const J_KOMMA = () => (EN ? "" : "|replace('.',',')");
const J_DATUM = (kurz = false) => (EN ? (kurz ? "%m/%d/%y" : "%m/%d/%Y") : kurz ? "%d.%m.%y" : "%d.%m.%Y");

const istZahl = (x) => x !== null && x !== undefined && x !== "" && isFinite(Number(x));
const zahl = (x, d = 0) =>
  istZahl(x) ? Number(x).toLocaleString(LOC(), { minimumFractionDigits: d, maximumFractionDigits: d }) : "–";
const euro = (x, d = 2) => (istZahl(x) ? zahl(x, d) + "\u00a0€" : "–");
const datum = (s) =>
  s ? (EN ? `${s.slice(5, 7)}/${s.slice(8, 10)}/${s.slice(0, 4)}` : `${s.slice(8, 10)}.${s.slice(5, 7)}.${s.slice(0, 4)}`) : "–";
const jahrVon = (s) => (s ? parseInt(String(s).slice(0, 4), 10) : null);

const SPARTEN = [
  { k: "strom", n: "Strom", icon: "mdi:flash", c: "#4F8EF7", farbe: "blue" },
  { k: "waermepumpe", n: "Wärmepumpe", icon: "mdi:heat-pump", c: "#20BF6B", farbe: "teal" },
  { k: "gas", n: "Gas", icon: "mdi:fire", c: "#FA8231", farbe: "deep-orange" },
];

/* ---------- Registry ---------- */

/** Hauptsensor `…_vertraege` der Integration (oder die angegebene Entität). */
function hauptsensor(hass, entity) {
  const alle = Object.values(hass.entities || {}).filter((e) => e.platform === DOMAIN);
  const e = entity
    ? alle.find((x) => x.entity_id === entity)
    : alle.find((x) => x.translation_key === "vertraege");
  if (e) return { entity_id: e.entity_id, device_id: e.device_id };
  return entity ? { entity_id: entity, device_id: null } : null;
}

/** translation_key → entity_id, beschränkt auf das Gerät des Hauptsensors. */
function registry(hass, deviceId) {
  const out = {};
  for (const e of Object.values(hass.entities || {})) {
    if (e.platform !== DOMAIN || !e.translation_key) continue;
    if (deviceId && e.device_id !== deviceId) continue;
    if (!(e.translation_key in out)) out[e.translation_key] = e.entity_id;
  }
  return out;
}

/** Aktiver Vertrag einer Sparte in einem Jahr (spätester Beginn gewinnt). */
function vertragImJahr(vertraege, jahr, sparte) {
  let best = null;
  for (const v of vertraege) {
    if (v.sparte !== sparte) continue;
    const von = jahrVon(v.vertragsbeginn);
    const bis = jahrVon(v.vertragsende) ?? 9999;
    if (von === null || von > jahr || bis < jahr) continue;
    if (!best || String(v.vertragsbeginn) > String(best.vertragsbeginn)) best = v;
  }
  return best;
}

/* ======================================================================
 * 1. Zeitstrahl-Karte
 * ==================================================================== */

/** Arbeitspreis eines Vertrags; bei dynamischem Tarif der bisherige Durchschnitt. */
const preisCt = (v) => (v.preis_sensor && istZahl(v.durchschnitt_ct) ? v.durchschnitt_ct : v.arbeitspreis_ct);

class EnergieZeitstrahlCard extends HTMLElement {
  setConfig(config) {
    this._config = Object.assign({ jahre: 6 }, config);
    this._sig = undefined;
    this._html = undefined;
    this._entsCache = undefined;
    if (this._hass) this.hass = this._hass;
  }

  static getStubConfig() {
    return {};
  }

  set hass(hass) {
    this._hass = hass;
    sprache(hass);
    if (this._config.title === undefined) this._config.title = t("Anbieter & Dokumente über die Jahre");
    if (hass.entities !== this._entsCache) {
      this._entsCache = hass.entities;
      this._haupt = hauptsensor(hass, this._config.entity);
      this._reg = this._haupt ? registry(hass, this._haupt.device_id) : {};
    }
    const ids = [this._haupt && this._haupt.entity_id, ...Object.values(this._reg)];
    const states = ids.map((id) => id && hass.states[id]);
    if (this._sig && states.every((s, n) => s === this._sig[n])) return;
    this._sig = states;
    this._st = this._haupt ? hass.states[this._haupt.entity_id] : undefined;
    this._render();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6 };
  }

  connectedCallback() {
    // Tippen außerhalb der Karte schließt das offene Fenster
    this._aussen = (ev) => {
      if (!this._offen || !this.shadowRoot || ev.composedPath().includes(this)) return;
      this.shadowRoot.querySelectorAll(".row.open").forEach((r) => r.classList.remove("open"));
      this._offen = null;
    };
    document.addEventListener("click", this._aussen);
  }

  disconnectedCallback() {
    if (this._aussen) document.removeEventListener("click", this._aussen);
  }

  _ent(key) {
    const id = this._reg[key];
    return id && this._hass ? this._hass.states[id] : undefined;
  }

  _sparten() {
    const a = this._st.attributes;
    const daten = [...(a.vertraege || []), ...(a.ist_werte || [])];
    return SPARTEN.filter((sp) => this._reg[`${sp.k}_effektivpreis_jahr`] || daten.some((x) => x.sparte === sp.k));
  }

  _btn(cls, icon, text, href, title) {
    const inner = `<ha-icon icon="${ESC(icon)}"></ha-icon><span>${ESC(text)}</span>`;
    return href
      ? `<a class="btn ${cls}" href="${ESC(href)}" target="_blank" rel="noopener" title="${ESC(title)}">${inner}</a>`
      : `<span class="btn ${cls}" title="${ESC(title)}">${inner}</span>`;
  }

  _daten() {
    const a = this._st.attributes;
    const url = String(a.paperless_url || "").replace(/\/$/, "");
    const vv = a.vertraege || [];
    const ii = a.ist_werte || [];
    const j0 = new Date().getFullYear();
    const alle = [
      ...vv.map((v) => jahrVon(v.vertragsbeginn)),
      ...vv.map((v) => Math.min(jahrVon(v.vertragsende) ?? j0, j0 + 1)),
      ...ii.map((i) => i.jahr),
    ].filter((x) => Number.isFinite(x));
    const max = Math.max(j0, ...alle);
    let min = Math.min(j0, ...alle);
    const n = Math.max(1, parseInt(this._config.jahre, 10) || 6);
    if (max - min + 1 > n) min = max - n + 1;
    const years = [];
    for (let y = min; y <= max; y++) years.push(y);
    const link = (id) => (url ? `${url}/documents/${encodeURIComponent(id)}/details` : null);
    const sparten = this._sparten();
    const zellen = {};
    for (const sp of sparten) {
      let vorher = null;
      years.forEach((y, idx) => {
        const v = vertragImJahr(vv, y, sp.k);
        const i = ii.find((x) => x.jahr === y && x.sparte === sp.k);
        const ids = (i && i.paperless_doc_ids) || [];
        const b = [];
        if (v) {
          if (v.paperless_doc_id) b.push(this._btn("ok", "mdi:file-document-outline", t("Vertrag"), link(v.paperless_doc_id), t("Vertrag in Paperless öffnen")));
          else if (url) b.push(this._btn("miss", "mdi:file-alert-outline", t("Vertrag"), null, t("Vertrag fehlt in Paperless")));
        }
        ids.forEach((d, k) =>
          b.push(this._btn("ok", "mdi:receipt-text-outline", ids.length > 1 ? `${t("Rechnung")} ${k + 1}` : t("Rechnung"), link(d), t("Rechnung in Paperless öffnen")))
        );
        if (i && !ids.length) b.push(this._btn("hand", "mdi:hand-back-left-outline", t("Rechnung"), null, t("Werte nur von Hand eingetragen, kein PDF")));
        else if (!i && y < j0 && (v || url)) b.push(this._btn("miss", "mdi:receipt-text-remove-outline", t("Rechnung"), null, t("Rechnung fehlt")));
        else if (!i && y === j0 && v) b.push(this._btn("wait", "mdi:clock-outline", t("Rechnung"), null, t("Schlussrechnung kommt {j}", { j: j0 + 1 })));
        let status;
        if (!v && !i) status = "leer";
        else if (!url) status = y < j0 ? (i ? "ok" : "fehlt") : "ok";
        else if (y < j0) status = ids.length ? (v && !v.paperless_doc_id ? "teil" : "ok") : i ? "teil" : "fehlt";
        else status = v && v.paperless_doc_id ? "ok" : "teil";
        const name = (v && v.anbieter) || (i && i.anbieter) || "–";
        const tarif = (v && v.tarif) || (i && i.tarif) || "";
        const wechsel = idx === 0 || (vorher !== null && name !== vorher);
        vorher = name;
        // effektiver Preis: Vorjahre aus Rechnung, laufendes Jahr Prognose, Zukunft aus Vertrag geschätzt
        let ct = null, art = "ist";
        if (i && i.verbrauch_kwh > 0 && y < j0 && istZahl(i.kosten_effektiv_eur)) ct = (i.kosten_effektiv_eur / i.verbrauch_kwh) * 100;
        else if (y === j0) {
          const e = this._ent(`${sp.k}_effektivpreis_jahr`);
          ct = e && istZahl(e.attributes.prognose_ct) ? Number(e.attributes.prognose_ct) : null;
          art = "prognose";
        } else if (v && y > j0) {
          const pk = this._ent(`${sp.k}_kosten_jahr_prognose`);
          const kwh = v.annahme_kwh || (pk ? parseFloat(pk.attributes.verbrauch_prognose_kwh) : NaN);
          if (kwh > 0) ct = (((kwh * preisCt(v)) / 100 + 12 * (v.grundpreis_eur_monat || 0) - (v.bonus_eur || 0)) / kwh) * 100;
          art = "schaetzung";
        }
        if (ct !== null && !isFinite(ct)) ct = null;
        zellen[`${y}|${sp.k}`] = {
          name, tarif, status, wechsel, btns: b.join(""), ct, art, v, i,
          ap: v ? preisCt(v) : i ? i.arbeitspreis_ct : null,
          bonus: v ? v.bonus_eur : i ? i.bonus_eur : null,
        };
      });
    }
    return { years, j0, zellen, sparten };
  }

  _render() {
    const root = this._shadow();
    if (!this._st) {
      const was = this._config.entity ? t("Entität {e} nicht gefunden", { e: this._config.entity }) : t("Energie-Auswertung ist nicht eingerichtet");
      const html = `<ha-card><div style="padding:16px">${ESC(was)}</div></ha-card>`;
      if (html !== this._html) root.innerHTML = this._html = html;
      return;
    }
    const d = this._daten();
    const body = !d.sparten.length
      ? `<div class="leerhinweis">${t("Noch keine Verträge eingetragen.")}</div>`
      : this._config.ansicht === "kacheln" ? this._kacheln(d) : this._zeitstrahl(d);
    const html = `<style>${CSS}</style><ha-card>
      ${this._config.title ? `<div class="title">${ESC(this._config.title)}</div>` : ""}
      ${body}
      ${this._config.legende === false || this._config.ansicht !== "kacheln" ? "" : `<div class="legende">
        <span><i class="dot ok"></i>${t("vollständig")}</span>
        <span><i class="dot teil"></i>${t("teilweise / von Hand")}</span>
        <span><i class="dot fehlt"></i>${t("fehlt")}</span>
        <span>${t("Buttons öffnen das PDF in Paperless")} · <b style="color:#f7b731">${t("gelb")}</b> = ${t("fehlt noch")}</span></div>`}
    </ha-card>`;
    if (html === this._html) return; // nichts geändert → DOM (und offene Zeile) bleibt
    this._html = html;
    root.innerHTML = html;
    if (this._offen) {
      const r = [...root.querySelectorAll(".row")].find((x) => x.dataset.key === this._offen);
      if (r) r.classList.add("open");
    }
  }

  _shadow() {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      // Touch: Zeile antippen klappt die Konditionen auf, erneutes Tippen schließt (Links bleiben klickbar)
      this.shadowRoot.addEventListener("click", (ev) => {
        if (ev.target.closest("a")) return;
        const row = ev.target.closest(".row");
        if (!row) return;
        const war = row.classList.contains("open");
        this.shadowRoot.querySelectorAll(".row.open").forEach((r) => r.classList.remove("open"));
        if (!war) row.classList.add("open");
        this._offen = war ? null : row.dataset.key;
      });
    }
    return this.shadowRoot;
  }

  /** Vorhersage Guthaben/Nachzahlung, nur beim laufenden Vertrag mit Abschlag. */
  _abschlagZeile(sp, v, zeile) {
    const e = this._ent(`${sp.k}_abschlag_saldo`);
    const a = e && e.attributes;
    if (!a || !istZahl(e.state) || a.vertrag_id !== v.id) return "";
    const s = Number(e.state);
    const saldo = (x) => `${t(x < 0 ? "Nachzahlung" : "Guthaben")} ${euro(Math.abs(x), 0)}`;
    const text = `<b class="${s < 0 ? "warn" : "gut"}">${saldo(s)}</b>`;
    const extra = [
      a.bonus_eur > 0 ? t("mit Bonus: {b}", { b: saldo(a.mit_bonus_eur) }) : "",
      t("passender Abschlag {b}", { b: euro(a.abschlag_passend_eur, 0) }),
    ].filter(Boolean).join(" · ");
    return zeile(t("Voraussichtlich"), `${text}<br><small>${extra}</small>`);
  }

  /** Zusatz beim dynamischen Tarif; Lücken nur für das laufende Jahr bekannt. */
  _dynamisch(sp, v) {
    const e = this._ent(`${sp.k}_kosten_jahr_bisher`);
    const n = e && e.attributes.stunden_ohne_preis;
    const jetzt = String(new Date().getFullYear());
    const luecke = n > 0 && v.vertragsende.slice(0, 4) >= jetzt && v.vertragsbeginn.slice(0, 4) <= jetzt;
    return `<br><small>${t("dynamisch, Stundenpreis")}${luecke ? ` · ${t("{n} Std. ohne Preis", { n })}` : ""}</small>`;
  }

  _info(sp, y, z, j0) {
    const zeile = (k, w) => `<tr><td>${k}</td><td>${w}</td></tr>`;
    const { v, i } = z;
    let h = "";
    if (v) {
      let kuend = v.gekuendigt ? `<span class="gut">✔ ${t("gekündigt")}</span>` : "–";
      if (!v.gekuendigt && v.kuendigung_bis) {
        const tg = Math.round((new Date(v.kuendigung_bis) - new Date()) / 864e5);
        kuend = `${t("bis")} <b>${ESC(datum(v.kuendigung_bis))}</b>${tg >= 0 ? ` <span class="${tg <= 42 ? "warn" : ""}">(${t("{n} Tage", { n: tg })})</span>` : ""}`;
      }
      const bonus = (v.bonus_eur || 0) > 0
        ? `${euro(v.bonus_eur)} ${v.bonus_ausgezahlt_am ? `<span class="gut">✔ ${ESC(datum(v.bonus_ausgezahlt_am))}</span>` : `<span class="warn">${t("offen")}</span>`}`
        : "–";
      h += `<div class="ih">${t("Vertrag")}${v.tarif ? " · " + ESC(v.tarif) : ""}</div><table>
        ${zeile(t("Arbeitspreis"), `<b>${v.preis_sensor ? "Ø " : ""}${zahl(preisCt(v), 2)} ct/kWh</b>${v.preis_sensor ? this._dynamisch(sp, v) : ""}`)}
        ${zeile(t("Grundpreis"), euro(v.grundpreis_eur_monat) + " / " + t("Monat"))}
        ${zeile(t("Bonus"), bonus + (v.bonus_details ? `<br><small>${ESC(v.bonus_details)}</small>` : ""))}
        ${zeile(t("Laufzeit"), `${ESC(datum(v.vertragsbeginn))} – ${ESC(datum(v.vertragsende))}`)}
        ${zeile(t("Kündigung"), kuend + (v.kuendigungsfrist ? `<br><small>${ESC(v.kuendigungsfrist)}</small>` : ""))}
        ${v.annahme_kwh || v.abschlag_eur_monat ? zeile(t("Annahme"), `${v.annahme_kwh ? zahl(v.annahme_kwh) + " " + t("kWh/Jahr") : "–"}${v.abschlag_eur_monat ? " · " + t("Abschlag") + " " + euro(v.abschlag_eur_monat, 0) : ""}`) : ""}
        ${this._abschlagZeile(sp, v, zeile)}
        </table>`;
    }
    if (i) {
      const ct = i.verbrauch_kwh && istZahl(i.kosten_effektiv_eur) ? (i.kosten_effektiv_eur / i.verbrauch_kwh) * 100 : null;
      h += `<div class="ih">${t("Abrechnung")} ${y}${i.paperless_doc_ids && i.paperless_doc_ids.length ? "" : " · " + t("von Hand")}</div><table>
        ${zeile(t("Verbrauch"), zahl(i.verbrauch_kwh) + " kWh")}
        ${istZahl(i.kosten_brutto_eur) ? zeile(t("vor Bonus"), euro(i.kosten_brutto_eur)) : ""}
        ${zeile(t("Bonus"), i.bonus_eur ? "−" + euro(i.bonus_eur) : "–")}
        ${zeile(t("effektiv"), `<b>${euro(i.kosten_effektiv_eur)}</b> · <b>${zahl(ct, 1)} ct/kWh</b>`)}
        ${i.hinweis ? zeile(t("Hinweis"), `<small>${ESC(i.hinweis)}</small>`) : ""}
        </table>`;
    } else if (y === j0) {
      const k = this._ent(`${sp.k}_kosten_jahr_prognose`);
      const e = this._ent(`${sp.k}_effektivpreis_jahr`);
      if (k) h += `<div class="ih">${t("Prognose")} ${y}</div><table>
        ${zeile(t("Verbrauch"), "~" + zahl(k.attributes.verbrauch_prognose_kwh) + " kWh")}
        ${zeile(t("Kosten"), `<b>~${euro(k.state, 0)}</b>${e ? ` · <b>${zahl(e.attributes.prognose_ct, 1)} ct/kWh</b>` : ""}`)}
        </table>`;
    }
    return h ? `<div class="info">${h}</div>` : "";
  }

  _zeitstrahl({ years, j0, zellen, sparten }) {
    const kopf = `<div></div>` + years.map((y) =>
      `<div class="year ${y === j0 ? "now" : ""}">${y}${y === j0 ? `<small>${t("jetzt")}</small>` : ""}</div>`).join("");
    const zeilen = sparten.map((sp) => {
      const werte = years.map((y) => zellen[`${y}|${sp.k}`].ct).filter((x) => x !== null);
      const lo = Math.min(...werte), hi = Math.max(...werte);
      // Ampel: günstig = grün (Hue 140) … teuer = rot (Hue 0)
      const farbe = (ct) => {
        if (ct === null) return "var(--divider-color)";
        const t = hi > lo ? (ct - lo) / (hi - lo) : 0;
        return `hsl(${Math.round(140 - 140 * t)}, 70%, 50%)`;
      };
      return `<div class="label" style="--c:${sp.c}"><ha-icon icon="${sp.icon}"></ha-icon><span>${t(sp.n)}</span></div>` +
        years.map((y, idx) => {
          const z = zellen[`${y}|${sp.k}`];
          const leer = z.status === "leer";
          const preis = z.ct === null ? "" :
            `<div class="ct" style="color:${farbe(z.ct)}">${z.art === "schaetzung" ? "~" : ""}${zahl(z.ct, 1)} ct${z.art === "prognose" ? "*" : ""}</div>`;
          const sub = [];
          if (istZahl(z.ap)) sub.push(`${t("AP")} ${zahl(z.ap, 2)}`);
          if (z.bonus) sub.push(`<ha-icon icon="mdi:gift-outline"></ha-icon>${zahl(z.bonus, 0)} €`);
          const tip = `${z.name}${z.tarif ? " – " + z.tarif : ""}${z.ct !== null ? ` · ${zahl(z.ct, 1)} ct/kWh ${t("effektiv")}` +
            ` (${t(z.art === "prognose" ? "Prognose" : z.art === "schaetzung" ? "Schätzung aus Vertrag" : "Rechnung")})` : ""}`;
          return `<div class="cell ${y === j0 ? "now" : ""} ${y > j0 ? "future" : ""} ${idx === 0 ? "first" : ""} ${idx === years.length - 1 ? "last" : ""}" style="--c:${sp.c}" title="${ESC(tip)}">
            <div class="track"><span class="dot ampel ${leer ? "leer" : ""} ${z.wechsel ? "wechsel" : ""}" style="--a:${farbe(z.ct)}"></span></div>
            <div class="name ${z.wechsel ? "wechsel" : ""}">${leer ? "" : ESC(z.name)}</div>
            ${preis}
            <div class="sub">${sub.join(" · ")}</div></div>`;
        }).join("");
    }).join("");
    return `<div class="grid" style="grid-template-columns: var(--lab, 96px) repeat(${years.length}, minmax(0, 1fr))">${kopf}${zeilen}</div>
      <div class="legende"><span>${t("effektiver Preis inkl. Grundpreis & Bonus:")}</span>
        <span class="skala"><i>${t("günstig")}</i><b></b><i>${t("teuer")}</i></span>
        <span>${t("* Prognose laufendes Jahr · ~ Schätzung aus Vertrag · ● Anbieterwechsel")}</span></div>`;
  }

  _pvZeile(y) {
    const am = this._ent("pv_amortisation");
    const r = am && Array.isArray(am.attributes.jahre) ? am.attributes.jahre.find((e) => e.jahr === y) : null;
    if (!r) return null;
    const url = String((this._st.attributes || {}).paperless_url || "").replace(/\/$/, "");
    const eeg = (Array.isArray(am.attributes.eeg_abrechnungen) ? am.attributes.eeg_abrechnungen : [])
      .filter((e) => e && typeof e.bis === "string" && parseInt(e.bis.slice(0, 4), 10) === y)
      .map((e) => {
        const ct = istZahl(e.verguetung_eur) && istZahl(e.einspeisung_kwh) && e.einspeisung_kwh > 0
          ? ` · ${zahl((e.verguetung_eur / e.einspeisung_kwh) * 100, 2)} ct/kWh` : "";
        const zeitraum = `${e.von ? ESC(datum(e.von)) + " – " : ""}${ESC(datum(e.bis))}`;
        const link = url && e.paperless_doc_id != null
          ? ` <a href="${ESC(`${url}/documents/${encodeURIComponent(e.paperless_doc_id)}/details`)}" target="_blank" rel="noopener">Paperless</a>` : "";
        return `<tr><td>${t("EEG-Abrechnung")}</td><td>${zeitraum}: ${zahl(e.einspeisung_kwh)} kWh → <b>${euro(e.verguetung_eur)}</b>${ct}${link}</td></tr>`;
      }).join("");
    const ap = am.attributes.eeg_anteil_prozent;
    const anteil = istZahl(ap) && ap < 100 ? ` (${zahl(ap)} % ${t("vergütet")})` : "";
    const info = `<div class="info"><div class="ih">PV ${y}${r.laufend ? " · " + t("bis heute") : ""}</div><table>
      <tr><td>${t("selbst genutzt")}</td><td>${zahl(r.eigenverbrauch_kwh)} kWh × ${zahl(r.arbeitspreis_ct, 2)} ct = <b>${euro(r.ersparnis_eur, 0)}</b> ${t("gespart")}</td></tr>
      <tr><td>${t("eingespeist")}</td><td>${zahl(r.einspeisung_kwh)} kWh → ${euro(r.einspeisung_eur, 0)}${anteil}</td></tr>
      ${r.eigenverbrauch_verguetung_eur > 0 ? `<tr><td>${t("Eigenverbrauchsvergütung")}</td><td>${euro(r.eigenverbrauch_verguetung_eur, 0)}</td></tr>` : ""}
      <tr><td>${t("Ertrag")}</td><td><b>${euro(r.ertrag_eur, 0)}</b></td></tr>
      ${eeg}
      ${r.hinweis ? `<tr><td>${t("Hinweis")}</td><td><small>${ESC(r.hinweis)}</small></td></tr>` : ""}
      </table></div>`;
    return `<div class="row" data-key="${y}-pv" style="--c:#F7B731">
      <div class="ico"><ha-icon icon="mdi:solar-power-variant"></ha-icon><span class="dot ok"></span></div>
      <div class="txt"><div class="anb">${t("PV-Anlage")}</div><div class="tar">${zahl(r.einspeisung_kwh)} kWh ${t("eingespeist")} · ${euro(r.ertrag_eur, 0)} ${t("Ertrag")}</div></div>
      ${info}</div>`;
  }

  _kacheln({ years, j0, zellen, sparten }) {
    const tiles = [...years].reverse().map((y) => {
      let rows = sparten.map((sp) => {
        const z = zellen[`${y}|${sp.k}`];
        return `<div class="row" data-key="${y}-${sp.k}" style="--c:${sp.c}">
          <div class="ico"><ha-icon icon="${sp.icon}"></ha-icon><span class="dot ${z.status}"></span></div>
          <div class="txt"><div class="anb">${ESC(z.name)}</div><div class="tar">${ESC(z.tarif || t(sp.n))}</div></div>
          <div class="btns right">${z.btns}</div>${this._info(sp, y, z, j0)}</div>`;
      }).join("");
      rows += this._pvZeile(y) || "";
      const offen = sparten.some((sp) => ["teil", "fehlt"].includes(zellen[`${y}|${sp.k}`].status));
      return `<div class="tile ${y === j0 ? "now" : ""} ${offen ? "offen" : ""}">
        <div class="thead"><span class="tyear">${y}</span>${y === j0 ? `<span class="pill">${t("jetzt")}</span>` : y > j0 ? `<span class="pill future">${t("kommt")}</span>` : ""}
        ${offen ? `<ha-icon class="warn" icon="mdi:alert-circle-outline" title="${t("Dokumente fehlen")}"></ha-icon>` : `<ha-icon class="fine" icon="mdi:check-circle-outline" title="${t("vollständig")}"></ha-icon>`}</div>
        ${rows}</div>`;
    }).join("");
    return `<div class="tiles">${tiles}</div>`;
  }
}

const CSS = `
  ha-card { padding: 16px 16px 12px; overflow: visible; container-type: inline-size; }
  .title { font-size: 16px; font-weight: 500; margin-bottom: 12px; color: var(--primary-text-color); }
  .leerhinweis { color: var(--secondary-text-color); padding: 8px 0; }
  /* Zeitstrahl */
  .grid { display: grid; row-gap: 6px; align-items: start; }
  .year { text-align: center; font-size: 13px; font-weight: 600; color: var(--secondary-text-color); padding: 4px 0 8px; }
  .year.now { color: var(--primary-text-color); }
  .year small { display: block; font-size: 10px; font-weight: 500; color: var(--primary-color); text-transform: uppercase; letter-spacing: .05em; }
  .label { display: flex; align-items: center; gap: 6px; font-weight: 600; font-size: 14px; color: var(--primary-text-color); height: 26px; }
  .label ha-icon { color: var(--c); --mdc-icon-size: 20px; }
  .cell { display: flex; flex-direction: column; align-items: center; min-width: 0; padding-bottom: 10px; border-radius: 12px; }
  .cell.now { background: color-mix(in srgb, var(--primary-text-color) 4%, transparent); }
  .track { position: relative; width: 100%; height: 26px; display: flex; align-items: center; justify-content: center; }
  .track::before { content: ""; position: absolute; left: 0; right: 0; top: 50%; height: 3px; transform: translateY(-50%);
                   background: color-mix(in srgb, var(--c) 45%, transparent); }
  .cell.first .track::before { left: 50%; }
  .cell.last .track::before { right: 50%; }
  .cell.future .track::before { background: repeating-linear-gradient(90deg, color-mix(in srgb, var(--c) 45%, transparent) 0 6px, transparent 6px 11px); }
  .name { margin-top: 4px; font-size: 13px; color: var(--secondary-text-color); max-width: 100%; padding: 0 4px; box-sizing: border-box;
          white-space: nowrap; overflow: hidden; text-overflow: ellipsis; text-align: center; }
  .name.wechsel { color: var(--primary-text-color); font-weight: 600; }
  .dot.ampel { width: 14px; height: 14px; border: 3px solid var(--card-background-color, #1c1c1c); background: var(--a);
               box-shadow: 0 0 0 2px color-mix(in srgb, var(--a) 45%, transparent); }
  .dot.ampel.wechsel { width: 20px; height: 20px; box-shadow: 0 0 0 2px var(--a); }
  .dot.ampel.leer { width: 8px; height: 8px; border: none; box-shadow: none; background: var(--divider-color); }
  .ct { margin-top: 2px; font-size: 15px; font-weight: 700; }
  .sub { margin-top: 1px; font-size: 11px; color: var(--secondary-text-color); display: flex; align-items: center; gap: 3px; white-space: nowrap; }
  .sub ha-icon { --mdc-icon-size: 12px; }
  .skala { gap: 6px !important; }
  .skala b { width: 90px; height: 6px; border-radius: 3px; background: linear-gradient(90deg, hsl(140,70%,50%), hsl(70,70%,50%), hsl(0,70%,50%)); }
  .skala i { font-style: normal; }
  /* gemeinsam */
  .dot { position: relative; z-index: 1; display: inline-block; width: 16px; height: 16px; border-radius: 50%; box-sizing: border-box;
         border: 3px solid var(--c); background: var(--card-background-color, var(--ha-card-background, #1c1c1c)); }
  .dot.ok { background: var(--c); }
  .dot.teil { background: linear-gradient(90deg, var(--c) 50%, var(--card-background-color, #1c1c1c) 50%); }
  .dot.fehlt { border-color: #f7b731; }
  .dot.leer { width: 8px; height: 8px; border: none; background: var(--divider-color); }
  .btns { display: flex; flex-wrap: wrap; justify-content: center; gap: 4px; margin-top: 6px; padding: 0 4px; }
  .btns.right { justify-content: flex-end; margin-top: 0; padding: 0; }
  .btn { display: inline-flex; align-items: center; gap: 4px; padding: 3px 9px 3px 7px; border-radius: 999px; font-size: 12px; line-height: 16px;
         text-decoration: none; border: 1px solid; white-space: nowrap; cursor: default; }
  .btn ha-icon { --mdc-icon-size: 14px; }
  a.btn { cursor: pointer; }
  .btn.ok { color: var(--primary-text-color); background: color-mix(in srgb, var(--c) 18%, transparent); border-color: color-mix(in srgb, var(--c) 55%, transparent); }
  .btn.ok ha-icon { color: var(--c); }
  a.btn.ok:hover { background: color-mix(in srgb, var(--c) 38%, transparent); }
  .btn.miss { color: #f7b731; border-color: #f7b73188; border-style: dashed; }
  .btn.hand { color: #f7b731; border-color: #f7b73166; background: #f7b73114; }
  .btn.wait { color: var(--secondary-text-color); border-color: var(--divider-color); border-style: dashed; }
  /* Kacheln */
  .tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 12px; }
  .tile { border: 1px solid var(--divider-color); border-radius: 14px; padding: 10px 12px; background: color-mix(in srgb, var(--primary-text-color) 2%, transparent); }
  .tile.now { border-color: color-mix(in srgb, var(--primary-color) 60%, transparent); }
  .tile.offen { border-left: 3px solid #f7b731; }
  .thead { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
  .tyear { font-size: 18px; font-weight: 700; color: var(--primary-text-color); }
  .pill { font-size: 10px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; padding: 2px 7px; border-radius: 999px;
          background: color-mix(in srgb, var(--primary-color) 20%, transparent); color: var(--primary-color); }
  .pill.future { background: color-mix(in srgb, var(--secondary-text-color) 15%, transparent); color: var(--secondary-text-color); }
  .thead ha-icon { margin-left: auto; --mdc-icon-size: 20px; }
  .thead .warn { color: #f7b731; }
  .thead .fine { color: #20BF6B; }
  /* schmal (Handy): Zeitstrahl kompakt */
  @container (max-width: 620px) {
    .grid { --lab: 26px; }
    .label span, .sub, .legende span:last-child { display: none; }
    .label ha-icon { --mdc-icon-size: 18px; }
    .year { font-size: 11px; }
    .year small { font-size: 8px; }
    .name { font-size: 10px; padding: 0 1px; }
    .ct { font-size: 12px; white-space: nowrap; }
    .dot.ampel { width: 12px; height: 12px; border-width: 2px; }
    .dot.ampel.wechsel { width: 16px; height: 16px; }
    ha-card { padding: 12px 8px 10px; }
    .tiles { grid-template-columns: 1fr; }
    .info { left: -8px; right: -8px; }
  }
  .row { position: relative; display: flex; align-items: center; gap: 10px; padding: 6px 4px; margin: 0 -4px; border-radius: 10px; cursor: pointer;
         border-top: 1px solid color-mix(in srgb, var(--divider-color) 60%, transparent); }
  .row.open { background: color-mix(in srgb, var(--c) 10%, transparent); }
  .info { display: none; position: absolute; left: 0; right: 0; top: calc(100% + 4px); z-index: 20; cursor: default;
          background: var(--card-background-color, var(--ha-card-background, #1c1c1c)); color: var(--primary-text-color);
          border: 1px solid color-mix(in srgb, var(--c) 50%, var(--divider-color)); border-radius: 12px; padding: 10px 12px;
          box-shadow: 0 10px 30px rgba(0,0,0,.45); font-size: 12px; }
  .row.open .info { display: block; }
  /* Hover nur bei echter Maus – auf Touch bleibt :hover sonst nach dem Antippen „kleben“ */
  @media (hover: hover) {
    .row:hover { background: color-mix(in srgb, var(--c) 10%, transparent); }
    .row:hover .info { display: block; }
  }
  .info .ih { font-weight: 700; font-size: 12px; color: var(--c); margin: 2px 0 4px; text-transform: uppercase; letter-spacing: .04em; }
  .info .ih:not(:first-child) { margin-top: 10px; }
  .info table { width: 100%; border-collapse: collapse; }
  .info td { padding: 2px 0; vertical-align: top; }
  .info td:first-child { color: var(--secondary-text-color); width: 34%; padding-right: 8px; }
  .info small { color: var(--secondary-text-color); }
  .info .warn { color: #f7b731; }
  .info .gut { color: #20BF6B; }
  .ico { position: relative; flex: 0 0 auto; width: 34px; height: 34px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
         background: color-mix(in srgb, var(--c) 18%, transparent); }
  .ico ha-icon { color: var(--c); --mdc-icon-size: 20px; }
  .ico .dot { position: absolute; right: -2px; bottom: -2px; width: 12px; height: 12px; border-width: 2px; }
  .txt { flex: 1 1 auto; min-width: 0; }
  .anb { font-size: 14px; font-weight: 600; color: var(--primary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tar { font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .legende { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 10px; font-size: 11px; color: var(--secondary-text-color); }
  .legende span { display: inline-flex; align-items: center; gap: 5px; }
  .legende .dot { width: 11px; height: 11px; border-width: 2px; --c: var(--secondary-text-color); }
`;

/* ======================================================================
 * 2. Eingabe-Karte
 * ==================================================================== */

const AKTIONEN = {
  vertrag_eintragen: ["Vertrag eintragen", "mdi:file-document-edit-outline"],
  ist_wert_eintragen: ["Ist-Wert eines Jahres eintragen", "mdi:counter"],
  bonus_erhalten: ["Bonus erhalten", "mdi:gift-outline"],
  vertrag_gekuendigt: ["Vertrag gekündigt", "mdi:file-cancel-outline"],
  vertrag_loeschen: ["Vertrag löschen", "mdi:file-remove-outline"],
  paperless_sync: ["Tarife aus Paperless laden", "mdi:file-sync-outline"],
  paperless_felder_anlegen: ["Paperless-Felder anlegen", "mdi:form-textbox"],
};

/** ha-form wird erst mit einem Karten-Editor registriert – vorher nachladen. */
async function haFormLaden() {
  if (customElements.get("ha-form")) return;
  try {
    const helfer = await window.loadCardHelpers();
    const karte = await helfer.createCardElement({ type: "entities", entities: [] });
    if (karte && karte.constructor.getConfigElement) await karte.constructor.getConfigElement();
  } catch (_e) {
    /* ohne Helfer bleibt nur das Warten auf ha-form */
  }
}

/** Feldnamen der Aktion → Attribute des gespeicherten Vertrags. */
const VERTRAG_ATTR = { beginn: "vertragsbeginn", ende: "vertragsende" };

class EnergieEingabeCard extends HTMLElement {
  setConfig(config) {
    if (!config || !config.aktion) throw new Error("aktion fehlt (z. B. vertrag_eintragen)");
    this._config = config;
    this._render();
  }

  static getStubConfig() {
    return { aktion: "vertrag_eintragen" };
  }

  set hass(hass) {
    const erst = !this._hass;
    this._hass = hass;
    sprache(hass);
    if (this._form) this._form.hass = hass;
    if (erst) {
      if (hass.loadBackendTranslation) hass.loadBackendTranslation("services", DOMAIN);
      this._render();
    }
  }

  getCardSize() {
    return 1;
  }

  getGridOptions() {
    return { columns: 12, rows: 1, min_columns: 4 };
  }

  _dienst() {
    const d = this._hass && this._hass.services && this._hass.services[DOMAIN];
    return d ? d[this._config.aktion] : undefined;
  }

  _titel() {
    const std = AKTIONEN[this._config.aktion];
    const dienst = this._dienst();
    return this._config.titel || (std && t(std[0])) || (dienst && dienst.name) || this._config.aktion;
  }

  _render() {
    if (!this._config) return;
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("click", (ev) => {
        const ziel = ev.target.closest("[data-a]");
        if (!ziel) return;
        const a = ziel.dataset.a;
        if (a === "oeffnen") this._oeffnen();
        else if (a === "abbrechen") this._dialog().close();
        else if (a === "senden") this._senden();
      });
    }
    const std = AKTIONEN[this._config.aktion];
    const icon = this._config.icon || (std && std[1]) || "mdi:pencil-plus";
    this.shadowRoot.innerHTML = `<style>${CSS_EINGABE}</style>
      <ha-card><button class="knopf" data-a="oeffnen">
        <span class="ico"><ha-icon icon="${ESC(icon)}"></ha-icon></span>
        <span class="t">${ESC(this._titel())}</span>
        <ha-icon class="pfeil" icon="mdi:chevron-right"></ha-icon></button></ha-card>
      <dialog>
        <div class="kopf">${ESC(this._titel())}</div>
        <div class="hinweis" hidden></div>
        <div class="formular"></div>
        <div class="fehler" hidden></div>
        <div class="aktionen">
          <button class="neben" data-a="abbrechen">${t("Abbrechen")}</button>
          <button class="haupt" data-a="senden">${t("Speichern")}</button>
        </div>
      </dialog>`;
    this._form = null;
  }

  _dialog() {
    return this.shadowRoot.querySelector("dialog");
  }

  _fehler(text) {
    const f = this.shadowRoot.querySelector(".fehler");
    f.textContent = text || "";
    f.hidden = !text;
  }

  async _oeffnen() {
    if (!this._hass) return;
    const dienst = this._dienst();
    const dialog = this._dialog();
    const box = this.shadowRoot.querySelector(".formular");
    this._fehler("");
    if (!dienst) {
      box.textContent = "";
      this._fehler(t("Aktion {a} gibt es nicht.", { a: `${DOMAIN}.${this._config.aktion}` }));
      dialog.showModal();
      return;
    }
    const felder = dienst.fields || {};
    const schema = [];
    const daten = {};
    for (const [name, f] of Object.entries(felder)) {
      if (!f || !f.selector) continue;
      schema.push({ name, selector: f.selector, required: !!f.required });
      if (f.default !== undefined) daten[name] = f.default;
      else if (name === "jahr") daten[name] = new Date().getFullYear();
    }
    this._felder = felder;
    this._auto = {};
    this._vorbelegtId = undefined;
    this._hinweis("");
    this._daten = this._vorbelegen(daten);
    box.textContent = "";
    if (schema.length) {
      await haFormLaden();
      const p = `component.${DOMAIN}.services.${this._config.aktion}.fields`;
      const form = document.createElement("ha-form");
      form.hass = this._hass;
      form.schema = schema;
      form.data = this._daten;
      form.computeLabel = (s) => this._hass.localize(`${p}.${s.name}.name`) || (felder[s.name] && felder[s.name].name) || s.name;
      form.computeHelper = (s) => this._hass.localize(`${p}.${s.name}.description`) || (felder[s.name] && felder[s.name].description) || "";
      form.localizeValue = (key) => this._hass.localize(`component.${DOMAIN}.selector.${key}`);
      form.addEventListener("value-changed", (ev) => {
        this._daten = this._vorbelegen(ev.detail.value);
        form.data = this._daten;
      });
      box.appendChild(form);
      this._form = form;
    } else {
      box.textContent = t("Diese Aktion braucht keine Eingaben.");
      this._form = null;
    }
    dialog.showModal();
  }

  _hinweis(text) {
    const h = this.shadowRoot.querySelector(".hinweis");
    if (!h) return;
    h.textContent = text || "";
    h.hidden = !text;
  }

  /** Verträge bzw. Abrechnungen aus dem Diagnose-Sensor (ohne Zählernummer und MaLo-ID). */
  _diagnose(attr) {
    for (const st of Object.values((this._hass && this._hass.states) || {})) {
      const a = st.attributes || {};
      if (st.entity_id.startsWith("sensor.") && Array.isArray(a.vertraege) && Array.isArray(a.ist_werte)) return a[attr];
    }
    return [];
  }

  _vertraege() {
    return this._diagnose("vertraege");
  }

  /** Was die Aktion überschreiben würde: Feld → gespeicherter Wert, dazu Kennung und Hinweis. */
  _quelle(d) {
    const a = this._config.aktion;
    const tag = (s) => (EN ? s : String(s).split("-").reverse().join("."));
    if (a === "ist_wert_eintragen") {
      if (!d.sparte || !d.jahr) return null;
      const e = this._diagnose("ist_werte").find((x) => x.sparte === d.sparte && String(x.jahr) === String(d.jahr));
      if (!e) return null;
      const w = { verbrauch_kwh: e.verbrauch_kwh, kosten_vor_bonus: e.kosten_brutto_eur, bonus: e.bonus_eur,
        anbieter: e.anbieter, hinweis: e.hinweis };
      // effektiv wird aus vor Bonus − Bonus berechnet; nur ohne Bruttowert vorausfüllen
      if (e.kosten_brutto_eur == null) w.kosten_effektiv = e.kosten_effektiv_eur;
      return { id: `${e.jahr}-${e.sparte}`, werte: w,
        hinweis: t("Bestehende Abrechnung {a}: Die Werte sind vorausgefüllt. Beim Speichern wird sie ersetzt.", { a: e.jahr }) };
    }
    const v = this._bestehend(d);
    if (!v) return null;
    const b = { a: v.anbieter, b: tag(v.vertragsbeginn) };
    if (a === "bonus_erhalten") {
      return { id: v.id, werte: { betrag: v.bonus_ausgezahlt_eur, datum: v.bonus_ausgezahlt_am },
        hinweis: v.bonus_ausgezahlt_am != null
          ? t("Vertrag {a} ({b}): Bonus bereits eingetragen, die Werte sind vorausgefüllt.", b)
          : t("Vertrag {a} ({b})", b) };
    }
    const w = {};
    for (const f of Object.keys(this._felder || {})) {
      if (!["jahr", "sparte", "gueltig_ab"].includes(f)) w[f] = v[VERTRAG_ATTR[f] || f];
    }
    if (v.preis_sensor && !v.arbeitspreis_ct) delete w.arbeitspreis_ct; // nur ein Platzhalter
    return { id: v.id, werte: w,
      hinweis: t("Bestehender Vertrag {a} ({b}): Die Werte sind vorausgefüllt. Ändere nur, was neu ist.", b) };
  }

  /** Vertrag, den die Aktion ergänzen würde – gleiche Regel wie im Backend. */
  _bestehend(d) {
    if (!d.sparte || !d.jahr) return null;
    const k = this._vertraege().filter((v) => v.sparte === d.sparte);
    if (d.gueltig_ab) return k.find((v) => v.vertragsbeginn === d.gueltig_ab) || null;
    const im = k.filter((v) => String(v.vertragsbeginn).slice(0, 4) === String(d.jahr));
    im.sort((a, b) => (a.vertragsbeginn < b.vertragsbeginn ? 1 : -1));
    return im[0] || null;
  }

  /** Beim Ändern die gespeicherten Werte vorausfüllen (Vertrag, Abrechnung, Bonus). */
  _vorbelegen(d) {
    if (!["vertrag_eintragen", "ist_wert_eintragen", "bonus_erhalten"].includes(this._config.aktion)) return d;
    const q = this._quelle(d);
    const id = q ? q.id : null;
    if (id === this._vorbelegtId) return d;
    const neu = { ...d };
    // vorher vorausgefüllte, nicht geänderte Werte wieder entfernen
    for (const [k, w] of Object.entries(this._auto)) if (neu[k] === w) delete neu[k];
    this._auto = {};
    if (q) {
      for (const [f, w] of Object.entries(q.werte)) {
        if (!(f in (this._felder || {}))) continue;
        if (w === null || w === undefined || w === "") continue;
        if (neu[f] !== undefined && neu[f] !== null && neu[f] !== "") continue;
        neu[f] = w;
        this._auto[f] = w;
      }
    }
    this._vorbelegtId = id;
    this._hinweis(q ? q.hinweis : "");
    return neu;
  }

  async _senden() {
    const daten = {};
    for (const [k, w] of Object.entries(this._daten || {})) {
      if (w === undefined || w === null || w === "") continue;
      // Nur der Vertrag wird ergänzt; Abrechnung und Bonus ersetzen, brauchen also alle Werte
      if (this._config.aktion === "vertrag_eintragen" && this._auto && k in this._auto && this._auto[k] === w) continue;
      daten[k] = w;
    }
    // Geleerter Preissensor: leer mitschicken, damit wieder der feste Preis gilt
    const ps = "preis_sensor";
    if (this._auto && this._auto[ps] && !(this._daten || {})[ps]) daten[ps] = "";
    const knopf = this.shadowRoot.querySelector('[data-a="senden"]');
    knopf.disabled = true;
    this._fehler("");
    try {
      const ergebnis = await this._hass.callService(DOMAIN, this._config.aktion, daten, undefined, false, true);
      const meldung = (ergebnis && ergebnis.response && ergebnis.response.meldung) || t("Gespeichert.");
      this._dialog().close();
      this.dispatchEvent(new CustomEvent("hass-notification", { detail: { message: String(meldung) }, bubbles: true, composed: true }));
    } catch (err) {
      this._fehler((err && (err.message || (err.error && err.error.message))) || String(err));
    } finally {
      knopf.disabled = false;
    }
  }
}

const CSS_EINGABE = `
  ha-card { height: 100%; }
  .knopf { all: unset; box-sizing: border-box; display: flex; align-items: center; gap: 12px; width: 100%; height: 100%; min-height: 56px;
           padding: 10px 12px; cursor: pointer; border-radius: var(--ha-card-border-radius, 12px); color: var(--primary-text-color); }
  .knopf:hover, .knopf:focus-visible { background: color-mix(in srgb, var(--primary-color) 8%, transparent); }
  .ico { flex: 0 0 auto; width: 36px; height: 36px; border-radius: 50%; display: flex; align-items: center; justify-content: center;
         background: color-mix(in srgb, var(--primary-color) 18%, transparent); color: var(--primary-color); }
  .t { flex: 1 1 auto; font-weight: 500; font-size: 14px; }
  .pfeil { color: var(--secondary-text-color); }
  dialog { border: none; border-radius: 16px; padding: 0; width: min(560px, calc(100vw - 32px)); max-height: calc(100vh - 48px);
           background: var(--card-background-color, var(--ha-card-background, #1c1c1c)); color: var(--primary-text-color);
           box-shadow: 0 12px 40px rgba(0,0,0,.5); }
  dialog[open] { display: flex; flex-direction: column; }
  dialog::backdrop { background: rgba(0,0,0,.5); }
  .kopf { font-size: 20px; font-weight: 500; padding: 20px 24px 8px; }
  .formular { padding: 8px 24px; overflow: auto; }
  .hinweis { margin: 4px 24px 0; padding: 8px 12px; border-radius: 8px; font-size: 13px;
             background: color-mix(in srgb, var(--primary-color) 10%, transparent); }
  .fehler { margin: 8px 24px; padding: 8px 12px; border-radius: 8px; color: var(--error-color, #db4437);
            background: color-mix(in srgb, var(--error-color, #db4437) 12%, transparent); }
  .aktionen { display: flex; justify-content: flex-end; gap: 8px; padding: 12px 24px 20px; }
  .aktionen button { font: inherit; font-weight: 500; padding: 8px 16px; border-radius: 999px; cursor: pointer; border: 1px solid transparent; }
  .aktionen button:disabled { opacity: .5; cursor: progress; }
  .neben { background: transparent; color: var(--primary-color); border-color: var(--divider-color) !important; }
  .haupt { background: var(--primary-color); color: var(--text-primary-color, #fff); }
`;

/* ======================================================================
 * 3. Vergleichs-Karte: Angebot gegen eigene Verträge, nur Rechnung, ohne Speichern
 * ==================================================================== */

/** Eingabe in eine Zahl wandeln; Komma und Punkt je nach Sprache, sonst null. */
function eingabeZahl(text, ganz = false) {
  let s = String(text ?? "").replace(/[\s €]/g, "");
  if (EN) s = s.replace(/,(?=\d{3}(\D|$))/g, "").replace(",", ".");
  else if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  // „2.556“ ist beim Verbrauch ein Tausenderpunkt, beim Preis ein Dezimalpunkt
  else if (ganz && /^\d{1,3}(\.\d{3})+$/.test(s)) s = s.replace(/\./g, "");
  return /^\d+(\.\d+)?$|^\.\d+$/.test(s) ? Number(s) : null;
}

/** Kosten für zwölf Monate vor Bonus. */
const jahreskosten = (kwh, ct, grund) => (kwh * ct) / 100 + 12 * (grund || 0);

const VERGLEICH_FELDER = [
  ["kwh", "Verbrauch", "kWh/Jahr"],
  ["ct", "Arbeitspreis", "ct/kWh"],
  ["grund", "Grundpreis", "€/Monat"],
  ["bonus", "Bonus", "€"],
];

/** Schlüssel für die Lesezeichen in den Benutzerdaten von Home Assistant (je HA-Benutzer). */
const LINKS_KEY = `${DOMAIN}_links`;

/** Adresse eines Lesezeichens prüfen: nur http(s), „https://“ darf fehlen; sonst null. */
function linkAdresse(text) {
  const s = String(text ?? "").trim();
  if (!s) return null;
  try {
    const u = new URL(/^[a-z][a-z0-9+.-]*:/i.test(s) ? s : `https://${s}`);
    return /^https?:$/.test(u.protocol) && u.hostname.includes(".") ? u.href : null;
  } catch (_e) {
    return null;
  }
}

class EnergieVergleichCard extends HTMLElement {
  setConfig(config) {
    this._config = config || {};
    this._werte = {};
  }

  static getStubConfig() {
    return {};
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6 };
  }

  set hass(hass) {
    this._hass = hass;
    sprache(hass);
    if (!this._links) this._linksLaden();
    const haupt = hauptsensor(hass, this._config.entity);
    const reg = haupt ? registry(hass, haupt.device_id) : {};
    const st = haupt && hass.states[haupt.entity_id];
    const sig = [st, ...SPARTEN.map((s) => hass.states[reg[`${s.k}_kosten_jahr_prognose`]]), hass.states[reg.jahreswerte]];
    if (this._sig && sig.every((x, n) => x === this._sig[n])) return;
    this._sig = sig;
    this._reg = reg;
    this._attr = (st && st.attributes) || {};
    const sparten = SPARTEN.filter((s) => reg[`${s.k}_kosten_jahr_prognose`]);
    const liste = sparten.map((s) => s.k).join();
    // Eingabefelder nur neu aufbauen, wenn sich die Sparten ändern – sonst ginge die Eingabe verloren
    if (this._liste !== liste) {
      this._liste = liste;
      this._sparten = sparten;
      if (!sparten.some((s) => s.k === this._k)) this._k = sparten.length ? sparten[0].k : null;
      this._aufbauen();
    } else this._rechnen();
  }

  /** Jahresverbrauch: Hochrechnung, im Januar (zu wenig Daten) Vorjahr oder Annahme. */
  _verbrauch(k) {
    const p = this._hass.states[this._reg[`${k}_kosten_jahr_prognose`]];
    const a = (p && p.attributes) || {};
    const heute = new Date();
    if (heute.getMonth() === 0) {
      const i = (this._attr.ist_werte || []).find((x) => x.sparte === k && x.jahr === heute.getFullYear() - 1);
      const w = (i && i.verbrauch_kwh) || a.annahme_vertrag_kwh;
      if (w > 0) return Math.round(w);
    }
    return a.verbrauch_prognose_kwh > 0 ? Math.round(a.verbrauch_prognose_kwh) : null;
  }

  /** Laufender Vertrag und bereits abgeschlossene Folgeverträge. */
  _vertraege() {
    const d = new Date();
    const heute = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    return (this._attr.vertraege || [])
      .filter((v) => v.sparte === this._k && preisCt(v) > 0 && (!v.vertragsende || v.vertragsende >= heute))
      .sort((a, b) => (a.vertragsbeginn < b.vertragsbeginn ? -1 : 1))
      .map((v) => ({ v, kommt: v.vertragsbeginn > heute }));
  }

  _aufbauen() {
    if (!this.shadowRoot) {
      this.attachShadow({ mode: "open" });
      this.shadowRoot.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" && ev.target.dataset.l) this._linkNeu();
      });
      this.shadowRoot.addEventListener("click", (ev) => {
        const l = ev.target.closest("[data-link]");
        if (l) {
          const a = l.dataset.link;
          if (a === "neu") this._linkNeu();
          else if (a === "bearbeiten") {
            this._bearbeiten = !this._bearbeiten;
            this._linksZeigen();
          } else this._linksSpeichern(this._links.filter((_x, n) => n !== Number(a)));
          return;
        }
        const b = ev.target.closest("[data-k]");
        if (!b || b.dataset.k === this._k) return;
        this._k = b.dataset.k;
        this._aufbauen();
      });
      this.shadowRoot.addEventListener("input", (ev) => {
        if (!ev.target.name) return;
        (this._werte[this._k] = this._werte[this._k] || {})[ev.target.name] = ev.target.value;
        this._rechnen();
      });
    }
    if (!this._k) {
      this.shadowRoot.innerHTML = `<style>${CSS_VERGLEICH}</style><ha-card>${t("Noch keine Verträge eingetragen.")}</ha-card>`;
      return;
    }
    const w = this._werte[this._k] || {};
    const chips = this._sparten.length < 2 ? "" : `<div class="chips">${this._sparten.map((s) =>
      `<button data-k="${s.k}" aria-pressed="${s.k === this._k}" style="--c:${s.c}"><ha-icon icon="${s.icon}"></ha-icon>${t(s.n)}</button>`).join("")}</div>`;
    this.shadowRoot.innerHTML = `<style>${CSS_VERGLEICH}</style><ha-card>${chips}
      <div class="felder">${VERGLEICH_FELDER.map(([n, l, e]) =>
        `<label><span>${t(l)}</span><span class="feld"><input name="${n}" type="text" inputmode="decimal" autocomplete="off" value="${ESC(w[n])}"><i>${t(e)}</i></span></label>`).join("")}</div>
      <div class="ergebnis"></div><div class="links"></div></ha-card>`;
    this._linksZeigen();
    this._rechnen();
  }

  async _linksLaden() {
    this._links = [];
    try {
      const { value } = await this._hass.callWS({ type: "frontend/get_user_data", key: LINKS_KEY });
      this._links = (Array.isArray(value) ? value : []).filter((l) => l && linkAdresse(l.url));
    } catch (_e) {
      /* ohne Benutzerdaten bleibt die Liste leer */
    }
    this._linksZeigen();
  }

  async _linksSpeichern(neu) {
    try {
      await this._hass.callWS({ type: "frontend/set_user_data", key: LINKS_KEY, value: neu });
      this._links = neu;
      this._linksZeigen();
    } catch (err) {
      this._linksZeigen((err && err.message) || String(err));
    }
  }

  _linkNeu() {
    const wert = (n) => this.shadowRoot.querySelector(`[data-l="${n}"]`).value.trim();
    const url = linkAdresse(wert("url"));
    if (!url) {
      this.shadowRoot.querySelector(".fehler").textContent = t("Bitte eine gültige Adresse eintragen, z. B. https://…");
      return;
    }
    this._linksSpeichern([...this._links, { name: wert("name") || new URL(url).hostname.replace(/^www\./, ""), url }]);
  }

  /** Lesezeichen des Benutzers, z. B. zu Vergleichsportalen. */
  _linksZeigen(fehler = "") {
    const box = this.shadowRoot && this.shadowRoot.querySelector(".links");
    if (!box) return;
    const b = this._bearbeiten;
    box.innerHTML = `<div class="chips">${(this._links || []).map((l, n) => b
      ? `<button data-link="${n}" title="${t("Link entfernen")}">${ESC(l.name)}<ha-icon icon="mdi:close"></ha-icon></button>`
      : `<a href="${ESC(linkAdresse(l.url))}" target="_blank" rel="noopener noreferrer">${ESC(l.name)}<ha-icon icon="mdi:open-in-new"></ha-icon></a>`).join("")}
      <button class="still" data-link="bearbeiten"><ha-icon icon="${b ? "mdi:check" : "mdi:bookmark-plus-outline"}"></ha-icon>${t(b ? "Fertig" : "Eigene Links")}</button></div>
      ${b ? `<div class="felder">
        <label><span>${t("Name")}</span><span class="feld"><input data-l="name" type="text" autocomplete="off"></span></label>
        <label><span>${t("Adresse")}</span><span class="feld"><input data-l="url" type="url" autocomplete="off" placeholder="https://…"></span></label>
        <div class="chips unten"><button data-link="neu"><ha-icon icon="mdi:plus"></ha-icon>${t("Hinzufügen")}</button></div></div>
        <p class="fehler">${ESC(fehler)}</p>` : ""}`;
  }

  _rechnen() {
    const box = this.shadowRoot && this.shadowRoot.querySelector(".ergebnis");
    if (!box) return;
    const w = this._werte[this._k] || {};
    const eigen = this._verbrauch(this._k);
    const feld = this.shadowRoot.querySelector('[name="kwh"]');
    feld.placeholder = eigen ? zahl(eigen) : "";
    const leer = (n) => !String(w[n] ?? "").trim();
    const kwh = leer("kwh") ? eigen : eingabeZahl(w.kwh, true);
    const ct = eingabeZahl(w.ct);
    const grund = leer("grund") ? 0 : eingabeZahl(w.grund);
    const bonus = leer("bonus") ? 0 : eingabeZahl(w.bonus);
    for (const [n] of VERGLEICH_FELDER) {
      const falsch = !leer(n) && eingabeZahl(w[n], n === "kwh") === null;
      this.shadowRoot.querySelector(`[name="${n}"]`).setAttribute("aria-invalid", String(falsch));
    }
    if (!(kwh > 0)) {
      box.innerHTML = `<p>${t("Bitte den Jahresverbrauch eintragen.")}</p>`;
      return;
    }
    const angebot = ct > 0 && grund !== null && bonus !== null
      ? { ohne: jahreskosten(kwh, ct, grund), mit: jahreskosten(kwh, ct, grund) - bonus } : null;
    const diff = (a, b) => {
      if (!angebot) return "";
      const d = Math.round(a - b);
      return d === 0 ? `<small>${t("gleich teuer")}</small>`
        : `<small class="${d < 0 ? "gut" : "warn"}">${t(d < 0 ? "Angebot {b} günstiger" : "Angebot {b} teurer", { b: euro(Math.abs(d), 0) })}</small>`;
    };
    const zeilen = this._vertraege().map(({ v, kommt }) => {
      const ohne = jahreskosten(kwh, preisCt(v), v.grundpreis_eur_monat);
      const mit = ohne - (v.bonus_eur || 0);
      return `<tr><th>${ESC(v.anbieter)}<small>${kommt ? t("ab {d}", { d: datum(v.vertragsbeginn) }) : t("läuft")} · ${v.preis_sensor ? "Ø " : ""}${zahl(preisCt(v), 2)} ct</small></th>
        <td>${euro(ohne, 0)}${angebot ? diff(angebot.ohne, ohne) : ""}</td><td>${euro(mit, 0)}${angebot ? diff(angebot.mit, mit) : ""}</td></tr>`;
    }).join("");
    box.innerHTML = `<table><thead><tr><td></td><td>${t("ohne Bonus")}</td><td>${t("mit Bonus")}</td></tr></thead><tbody>${zeilen}
      <tr class="angebot"><th>${t("Angebot")}${angebot ? "" : `<small>${t("Arbeitspreis eintragen")}</small>`}</th><td>${angebot ? euro(angebot.ohne, 0) : "–"}</td><td>${angebot ? euro(angebot.mit, 0) : "–"}</td></tr></tbody></table>
      <p>${t("Kosten für 12 Monate mit {k} kWh. Preise brutto eingeben. Einen Bonus gibt es meist nur im ersten Jahr. Das Angebot wird nicht gespeichert.", { k: zahl(kwh) })}</p>`;
  }
}

const CSS_VERGLEICH = `
  ha-card { padding: 16px; color: var(--primary-text-color); }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
  .chips button, .chips a { font: inherit; text-decoration: none; font-size: 14px; display: inline-flex; align-items: center; gap: 6px; padding: 6px 14px; cursor: pointer;
                  border-radius: 999px; border: 1px solid var(--divider-color); background: transparent; color: var(--primary-text-color); }
  .chips ha-icon { --mdc-icon-size: 18px; color: var(--c, var(--secondary-text-color)); }
  .links { margin-top: 16px; }
  .links .chips { margin-bottom: 0; }
  .links .felder { margin-top: 12px; }
  .links .still { border-color: transparent; color: var(--secondary-text-color); }
  .links .unten { align-items: end; }
  .links .fehler { color: var(--error-color, #db4437); }
  .chips button[aria-pressed="true"] { border-color: var(--c); background: color-mix(in srgb, var(--c) 18%, transparent); font-weight: 600; }
  .felder { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 12px; }
  label > span:first-child { display: block; font-size: 12px; color: var(--secondary-text-color); margin-bottom: 4px; }
  .feld { display: flex; align-items: center; gap: 6px; padding: 0 10px; border: 1px solid var(--divider-color); border-radius: 10px; }
  .feld:focus-within { border-color: var(--primary-color); }
  .feld:has([aria-invalid="true"]) { border-color: var(--error-color, #db4437); }
  .feld i { font-style: normal; font-size: 12px; color: var(--secondary-text-color); white-space: nowrap; }
  input { all: unset; flex: 1 1 auto; min-width: 0; width: 100%; height: 40px; font-size: 16px; }
  input::placeholder { color: var(--secondary-text-color); }
  table { width: 100%; border-collapse: collapse; margin-top: 16px; font-size: 16px; }
  thead td { font-size: 12px; color: var(--secondary-text-color); }
  th { text-align: left; font-weight: 500; }
  td { text-align: right; font-variant-numeric: tabular-nums; }
  th, td { padding: 8px 0 8px 8px; vertical-align: top; }
  th { padding-left: 0; }
  tbody tr { border-top: 1px solid var(--divider-color); }
  tbody small { display: block; font-size: 12px; font-weight: 400; color: var(--secondary-text-color); }
  .angebot > * { font-weight: 700; }
  small.gut { color: #20BF6B; }
  small.warn { color: #f7b731; }
  p { margin: 12px 0 0; font-size: 12px; color: var(--secondary-text-color); }
`;

/* ======================================================================
 * 4. Dashboard-Strategie
 * ==================================================================== */

const ZAEHLER = [
  { k: "netzbezug", n: "Netzbezug", c: "#4F8EF7" },
  { k: "einspeisung", n: "Einspeisung", c: "#A55EEA" },
  { k: "pv", n: "PV-Erzeugung", c: "#F7B731" },
  { k: "waermepumpe", n: "Wärmepumpe", c: "#20BF6B" },
  { k: "gas", n: "Gas", c: "#FA8231" },
];

/** Jinja: Zahl deutsch formatiert, None/unknown → „–“. */
const J_ZAHL = (expr, d = 0) =>
  `{% set x = ${expr} %}{{ ('%.${d}f'|format(x|float))${J_KOMMA()} if x is not none and x|is_number else '–' }}`;

/** Monatsdiagramm aus den bereinigten Monatswerten der Integration
 *  (Attribut ``monate`` des Jahreswerte-Sensors). Beide Jahre liegen auf den
 *  Monaten des laufenden Jahres, damit die Säulen nebeneinander stehen. */
function apexMonat(titel, quelle, zaehler, farbe) {
  const gen = (versatz) =>
    // Kurz warten, bis das Sections-Layout steht: sonst zeichnet ApexCharts mit der
    // Breite vor dem Layout und schneidet die letzten Monate ab
    "await new Promise((r) => setTimeout(r, 500)); const j = new Date().getFullYear();" +
    ` const w = ((entity.attributes.monate || {})['${zaehler}'] || {})[String(j - ${versatz})] || [];` +
    " return w.map((v, i) => [new Date(j, i, 15).getTime(), v]).filter((p) => p[1] !== null);";
  return {
    type: "custom:apexcharts-card",
    graph_span: "364d",
    span: { start: "year" },
    update_interval: "15min",
    header: { show: true, title: titel, show_states: false },
    apex_config: {
      chart: { toolbar: { show: false }, height: 280, redrawOnParentResize: true, redrawOnWindowResize: true },
      plotOptions: { bar: { borderRadius: 4, columnWidth: "70%" } },
      xaxis: { labels: { format: "MMM" } },
      yaxis: { labels: { formatter: "EVAL:v => Math.round(v)" } },
      tooltip: { x: { format: "MMMM" } },
      legend: { show: true, position: "top" },
      grid: { borderColor: "rgba(128,128,128,0.15)" },
      dataLabels: { enabled: false },
    },
    grid_options: { columns: 12 },
    series: [
      { entity: quelle, name: t("dieses Jahr"), type: "column", color: farbe, unit: "kWh", float_precision: 1, show: { legend_value: false },
        data_generator: gen(0) },
      { entity: quelle, name: t("Vorjahr"), type: "column", color: "#5D6B82", unit: "kWh", float_precision: 1, show: { legend_value: false },
        data_generator: gen(1) },
    ],
  };
}

function hinweisFehlend(fehlend) {
  return {
    type: "markdown",
    content:
      `**${t("Für dieses Dashboard fehlen Karten:")}** ${fehlend.map(ESC).join(", ")}.\n\n` +
      t("Installiere sie über HACS (Frontend) und lade die Seite neu. Danach das Dashboard erneut öffnen."),
  };
}

/** Kachel: Mushroom-Template, sonst Kachel-Karte aus dem Core. */
function kachel(mushroom, entity, primary, secondary, icon, farbe) {
  if (mushroom) return { type: "custom:mushroom-template-card", entity, primary, secondary, icon, color: farbe, tap_action: { action: "more-info" } };
  const tile = { type: "tile", entity, icon };
  if (!String(farbe).includes("{")) tile.color = farbe; // Kachel-Karte kennt keine Templates
  return tile;
}

/* ---------- Übersicht (Aufbau wie das Dashboard /energie-jahre) ---------- */

// Wartet kurz, bis das Sections-Layout steht (sonst falsche Diagrammbreite)
const WARTE = "await new Promise((r) => setTimeout(r, 500)); ";

const APEX_BASIS = {
  toolbar: { show: false },
  redrawOnParentResize: true,
  redrawOnWindowResize: true,
};

/** Jahresdiagramm über 5 Jahre (aktuelles Jahr rechts). */
// Anzahl Jahre in den Jahresdiagrammen (2–5, je nachdem, seit wann es Daten gibt)
let JAHRE_SPANNE = 5;

function apexJahre(titel, apex, series, extra = {}) {
  return {
    type: "custom:apexcharts-card",
    graph_span: `${JAHRE_SPANNE}y`,
    span: { end: "year", offset: "-182d" },
    update_interval: "15min",
    header: { show: true, title: titel, show_states: false },
    apex_config: {
      // Ein Strich je Jahr; sonst wiederholt ApexCharts bei wenigen Jahren die Jahreszahl
      xaxis: { labels: { format: "yyyy", hideOverlappingLabels: false, style: { fontSize: "11px" } }, tickAmount: JAHRE_SPANNE },
      legend: { show: true, position: "top" },
      grid: { borderColor: "rgba(128,128,128,0.15)" },
      tooltip: { x: { format: "yyyy" } },
      ...apex,
      chart: { ...APEX_BASIS, height: 320, ...(apex.chart || {}) },
    },
    series,
    grid_options: { columns: "full" },
    ...extra,
  };
}

/** Kosten je Jahr; laufendes Jahr = Prognose. */
function kostenDiagramm(jw, sparten, reg) {
  return apexJahre(t("Kosten effektiv (€) · aktuelles Jahr = Prognose"), {
    chart: { stacked: sparten.length > 1 },
    plotOptions: { bar: { borderRadius: 6, borderRadiusApplication: "end", borderRadiusWhenStacked: "last", columnWidth: "60%",
      dataLabels: { total: { enabled: true, formatter: `EVAL:v => Math.round(v).toLocaleString('${LOC()}') + ' €'`,
        style: { fontSize: "12px", fontWeight: 600 } } } } },
    yaxis: { labels: { formatter: `EVAL:v => Math.round(v).toLocaleString('${LOC()}')` } },
    dataLabels: { enabled: false },
  }, sparten.map((s) => ({
    entity: jw, name: t(s.n), type: "column", color: s.c, show: { in_header: false },
    data_generator: WARTE +
      "const j = entity.attributes.jahre || {}; const y0 = new Date().getFullYear();" +
      ` const p = parseFloat((hass.states['${reg[`${s.k}_kosten_jahr_prognose`]}'] || {}).state);` +
      ` return Object.keys(j).map(Number).sort().map((y) => [new Date(y, 0, 1).getTime(),` +
      ` y === y0 && !isNaN(p) ? Math.round(p) : Math.round(((j[y] || {})['${s.k}'] || {}).eur || 0)]);`,
  })));
}

/** Effektiver Preis je Jahr; laufendes Jahr = Prognose. */
function preisDiagramm(jw, sparten, reg) {
  return apexJahre(t("Effektiver Preis (ct/kWh)"), {
    stroke: { curve: "smooth", width: 3 },
    markers: { size: 5 },
    yaxis: { labels: { formatter: `EVAL:v => Math.round(v).toLocaleString('${LOC()}')` } },
    dataLabels: { enabled: true, formatter: EN ? "EVAL:v => v.toFixed(1)" : "EVAL:v => v.toFixed(1).replace('.', ',')" },
  }, sparten.map((s) => ({
    entity: jw, name: t(s.n), type: "line", color: s.c, extend_to: false, show: { in_header: false },
    data_generator: WARTE +
      "const j = entity.attributes.jahre || {}; const y0 = new Date().getFullYear();" +
      ` const e = hass.states['${reg[`${s.k}_effektivpreis_jahr`]}'];` +
      " const p = parseFloat(((e || {}).attributes || {}).prognose_ct);" +
      " const d = [];" +
      ` Object.keys(j).map(Number).sort().forEach((y) => { const v = y === y0 ? p : (((j[y] || {})['${s.k}'] || {}).effektiv_ct);` +
      " if (v != null && !isNaN(v)) d.push([new Date(y, 0, 1).getTime(), v]); });" +
      " return d;",
  })));
}

/** Verbrauch je Jahr: Strom/PV links, Gas rechts. */
function verbrauchDiagramm(jw, sparten, pv) {
  const reihe = (name, farbe, pfad, achse) => ({
    entity: jw, name: t(name), type: "column", color: farbe, show: { in_header: false }, yaxis_id: achse,
    data_generator: WARTE +
      "const j = entity.attributes.jahre || {};" +
      ` return Object.keys(j).map(Number).sort().map((y) => { const w = j[y] || {}; const v = ${pfad};` +
      " return [new Date(y, 0, 1).getTime(), v != null ? Math.round(v) : 0]; });",
  });
  const series = [];
  if (sparten.some((s) => s.k === "strom")) series.push(reihe("Netzbezug", "#4F8EF7", "(w.strom || {}).kwh ?? w.netzbezug_kwh", "strom"));
  if (pv) {
    series.push(reihe("PV-Erzeugung", "#F7B731", "w.pv_kwh", "strom"));
    series.push(reihe("Einspeisung", "#20BF6B", "w.einspeisung_kwh", "strom"));
  }
  if (sparten.some((s) => s.k === "waermepumpe")) series.push(reihe("Wärmepumpe", "#26DE81", "(w.waermepumpe || {}).kwh", "strom"));
  const gas = sparten.some((s) => s.k === "gas");
  if (gas) series.push(reihe("Gas", "#FA8231", "(w.gas || {}).kwh", "gas"));
  const achse = (id, opposite) => ({ id, min: 0, opposite, apex_config: {
    labels: { formatter: `EVAL:v => Math.round(v).toLocaleString('${LOC()}')` }, forceNiceScale: true, tickAmount: 4 } });
  return apexJahre(t(gas && series.length > 1 ? "Verbrauch (kWh) · Strom/PV links · Gas rechts" : "Verbrauch (kWh)"), {
    plotOptions: { bar: { borderRadius: 6, columnWidth: "75%" } },
    dataLabels: { enabled: false },
  }, series, {
    yaxis: [achse("strom", false), ...(gas ? [achse("gas", series.length > 1)] : [])],
  });
}

/** Jinja: Vertrag einer Sparte, der im Jahr (heute + d) beginnt; für das laufende
 *  Jahr zuerst der heute gültige, auch wenn er schon im Vorjahr begonnen hat. */
const J_VERTRAG = (vt, sparte, d) =>
  `{% set a = (state_attr('${vt}','vertraege') or []) | selectattr('sparte','eq','${sparte}') | list %}` +
  `{% set l = a | selectattr('vertragsbeginn','match', (now().year + ${d})|string) | list %}` +
  (d ? "" : `{% set h = now().strftime('%Y-%m-%d') %}` +
    `{% set l = (a | selectattr('vertragsbeginn','le',h) | selectattr('vertragsende','ge',h) | list) or l %}`) +
  `{% set v = l[-1] if l else none %}`;

function vertragsKachel(vt, s, d, nav) {
  const v = J_VERTRAG(vt, s.k, d);
  return {
    type: "custom:mushroom-template-card",
    grid_options: { columns: 12 },
    icon: d ? ({ strom: "mdi:flash-outline", gas: "mdi:fire-circle", waermepumpe: "mdi:heat-pump-outline" }[s.k] || s.icon) : s.icon,
    color: `${v}{{ '${s.farbe}' if v else 'disabled' }}`,
    primary: `${v}{{ (v.anbieter ~ ' · ' ~ v.tarif) if v else '${t("noch kein Vertrag")}' }}`,
    secondary: `${v}{{ now().year + ${d} }}{% if v %} · {{ (('Ø %.2f'|format(v.durchschnitt_ct)) if v.preis_sensor and v.durchschnitt_ct else v.arbeitspreis_ct|string)${J_KOMMA()} }} ct · ` +
      `{{ '%.2f'|format(v.grundpreis_eur_monat or 0)${J_KOMMA()} }} €/${t("M")} · ${t("Bonus")} {{ '%.0f'|format(v.bonus_eur or 0) }} €` +
      `{% if v.gekuendigt %} · ${t("gekündigt")}{% elif v.kuendigung_bis %} · ${t("kündigen bis")} {{ as_timestamp(v.kuendigung_bis)|timestamp_custom('${J_DATUM(true)}') }}{% endif %}{% endif %}`,
    badge_icon: `${v}{% if v and v.gekuendigt %}mdi:check{% elif v and v.kuendigung_bis and (as_datetime(v.kuendigung_bis).date() - now().date()).days <= 42 %}mdi:alert{% endif %}`,
    badge_color: `${v}{{ 'green' if v and v.gekuendigt else 'red' }}`,
    tap_action: { action: "navigate", navigation_path: nav },
  };
}

function pvBilanz(a, vt, nav, mushroom) {
  const diagramm = {
    type: "custom:apexcharts-card",
    graph_span: "8y",
    span: { start: "year", offset: "-2y" },
    update_interval: "15min",
    header: { show: true, title: t("Kaufpreis vs. Ertrag (€)"), show_states: false },
    experimental: { color_threshold: true },
    apex_config: {
      chart: { ...APEX_BASIS, height: 250 },
      xaxis: { labels: { format: "yyyy" } },
      yaxis: { labels: { formatter: `EVAL:v => Math.round(v).toLocaleString('${LOC()}') + ' €'` } },
      legend: { show: true, position: "top" },
      grid: { borderColor: "rgba(128,128,128,0.15)" },
      tooltip: { x: { format: "MM/yyyy" }, y: { formatter: `EVAL:v => (v > 0 ? '+' : '') + Math.round(v).toLocaleString('${LOC()}') + ' €'` } },
      annotations: { yaxis: [{ y: 0, borderColor: "#20BF6B", strokeDashArray: 0,
        label: { text: t("Gewinnschwelle"), position: "left", textAnchor: "start", style: { background: "#20BF6B", color: "#fff" } } }] },
      dataLabels: { enabled: false },
    },
    series: [
      { entity: a, name: t("Bilanz (Ist)"), type: "area", curve: "straight", stroke_width: 3, color: "#EB3B5A", opacity: 0.3,
        extend_to: false, unit: "€", show: { in_header: false, legend_value: false },
        color_threshold: [{ value: -1e9, color: "#EB3B5A" }, { value: -1, color: "#EB3B5A" }, { value: 0, color: "#20BF6B" }],
        data_generator: WARTE +
          "const a = entity.attributes; const inv = a.investition_netto_eur; if (inv == null) return [];" +
          " const jahre = Array.isArray(a.jahre) ? a.jahre : [];" +
          " const s = a.inbetriebnahme ? new Date(a.inbetriebnahme).getTime() : (jahre.length ? new Date(jahre[0].jahr, 0, 1).getTime() : Date.now());" +
          " let cum = 0; const p = [[s, -Math.round(inv)]];" +
          " jahre.forEach((r) => { cum += r.ertrag_eur || 0; p.push([r.laufend ? Date.now() : new Date(r.jahr, 11, 31).getTime(), Math.round(cum - inv)]); });" +
          " return p;" },
      { entity: a, name: t("Prognose"), type: "line", curve: "straight", stroke_width: 2, stroke_dash: 6, color: "#9AA0A6",
        extend_to: false, unit: "€", show: { in_header: false, legend_value: false },
        data_generator: WARTE +
          "const a = entity.attributes; const inv = a.investition_netto_eur; const per = a.ertrag_pro_jahr_eur; if (inv == null) return [];" +
          " let v = (a.amortisiert_eur || 0) - inv; let t = Date.now(); const p = [[t, Math.round(v)]];" +
          " for (let i = 0; i < 25 && per > 0; i++) { t += 365.25 * 864e5; v += per; p.push([t, Math.round(v)]); if (v > per * 0.8) break; }" +
          " return p;" },
    ],
    grid_options: { columns: "full" },
  };
  const f = (x) => (EN ? `'{:,.0f}'.format(${x})` : `'{:,.0f}'.format(${x}).replace(',', '.')`);
  const karte = mushroom ? {
    type: "custom:mushroom-template-card",
    entity: a,
    grid_options: { columns: 12 },
    icon: "mdi:scale-balance",
    color: `{{ 'green' if states('${a}')|float(0) >= 100 else 'amber' }}`,
    primary: `{% set a = states['${a}'].attributes %}{% if a.investition_netto_eur is number %}{% set b = a.amortisiert_eur - a.investition_netto_eur %}` +
      `${t("Bilanz")} {{ '+' if b > 0 }}{{ ${f("b")} }} € · {{ states('${a}')${J_KOMMA()} }} % ${t("amortisiert")}{% else %}${t("Investition fehlt")}{% endif %}`,
    secondary: `{% set a = states['${a}'].attributes %}{% for r in a.jahre or [] %}{{ r.jahr }}{{ ' ${t("bisher")}' if r.laufend }}: +{{ ${f("r.ertrag_eur")} }} €{{ ' · ' if not loop.last }}{% endfor %}` +
      `{% set aus = (a.eeg_abrechnungen or []) | map(attribute='verguetung_eur') | sum %}{% set soll = (a.jahre or []) | map(attribute='einspeisung_eur') | sum + (a.jahre or []) | map(attribute='eigenverbrauch_verguetung_eur', default=0) | sum %}` +
      ` · ${t("davon EEG")} {{ ${f("aus")} }} € ${t("erhalten")}, {{ ${f("[soll - aus, 0]|max")} }} € ${t("offen")}` +
      `{% if a.rest_eur == 0 %} · ${t("amortisiert")}{% if a.amortisiert_ca %} ${t("seit ca.")} {{ as_timestamp(a.amortisiert_ca)|timestamp_custom('%m/%Y') }}{% endif %}` +
      `{% else %} · ${t("im Plus ca.")} {{ as_timestamp(a.amortisiert_ca)|timestamp_custom('%m/%Y') if a.amortisiert_ca else '–' }}{% endif %}`,
    features: [{ type: "bar-gauge", min: 0, max: 100 }],
    features_position: "bottom",
    tap_action: { action: "navigate", navigation_path: nav },
  } : { type: "tile", entity: a, grid_options: { columns: 12 } };
  return [diagramm, karte];
}

/** Kacheln „Laufendes Jahr“ (je nach Bildschirmbreite 6, 3 oder 2 pro Zeile). */
function kachelReihe(karten) {
  const varianten = [
    [6, "(min-width: 1100px)", false],
    [3, "(min-width: 700px) and (max-width: 1099px)", false],
    [2, "(max-width: 699px)", true],
  ];
  return varianten.map(([spalten, mq, vertikal]) => ({
    type: "grid", columns: spalten, square: false,
    cards: karten.map((k) => (vertikal && k.type === "custom:mushroom-template-card" ? { ...k, vertical: true } : k)),
    grid_options: { columns: "full" },
    visibility: [{ condition: "screen", media_query: mq }],
  }));
}

function uebersicht({ hass, reg, vt, sparten, pv, mushroom, apex, fehlend, zaehler, nav }) {
  const tap = { action: "navigate", navigation_path: nav };
  const mk = (entity, primary, secondary, icon, farbe, badge) => {
    if (!mushroom) return kachel(false, entity, primary, secondary, icon, farbe);
    return { type: "custom:mushroom-template-card", primary, secondary, icon, color: farbe,
      ...(badge ? { badge_icon: badge, badge_color: "green" } : {}), tap_action: tap };
  };

  /* Kacheln */
  const karten = [];
  if (sparten.length) {
    const summe = sparten.map((s) => `states('${reg[`${s.k}_kosten_jahr_prognose`]}')|float(0)`).join(" + ");
    karten.push(mk(reg[`${sparten[0].k}_kosten_jahr_prognose`], `{{ '%.0f'|format(${summe}) }} €`,
      `${t("Energiekosten")} {{ now().year }} · ${t("Prognose")}`, "mdi:cash-multiple", "green"));
  }
  for (const s of sparten) {
    const eff = reg[`${s.k}_effektivpreis_jahr`];
    const preis = reg[`${s.k}_preis_aktuell`];
    if (!eff) continue;
    karten.push(mk(eff,
      `${J_ZAHL(`state_attr('${eff}','prognose_ct')`, 1)} ct/kWh`,
      `${t(s.n)} ${t("effektiv")}` + (preis ? ` · ${t("AP")} ${J_ZAHL(`states('${preis}')|float(0) * 100`, 2)} ct` : ""),
      s.icon, s.farbe));
  }
  if (reg.waermepumpe_anteil_stromkosten) {
    const wp = reg.waermepumpe_anteil_stromkosten;
    karten.push(mk(wp, `${J_ZAHL(`states('${wp}')`, 0)} €`,
      `${t("Wärmepumpe")} · ${t("Anteil Stromkosten")} ${J_ZAHL(`state_attr('${wp}','anteil_prozent')`, 0)} %`, "mdi:heat-pump", "teal"));
  }
  if (pv) {
    karten.push(mk(reg.pv_autarkiegrad_jahr,
      `${J_ZAHL(`states('${reg.pv_autarkiegrad_jahr}')`, 1)} %`,
      reg.pv_eigenverbrauchsquote_jahr ? `${t("Autarkie")} · ${t("Eigenverbrauch")} ${J_ZAHL(`states('${reg.pv_eigenverbrauchsquote_jahr}')`, 1)} %` : t("Autarkie"),
      "mdi:solar-power-variant", "amber"));
  }
  if (reg.kuendigung_naechste) {
    const k = reg.kuendigung_naechste;
    karten.push(mk(k,
      `{% set t = state_attr('${k}','tage') %}{{ (t ~ ' ${t("Tage")}') if t is not none else '–' }}`,
      `{% set v = state_attr('${k}','vertrag') %}{% if has_value('${k}') and v %}${t("Frist")} {{ as_timestamp(states('${k}'))|timestamp_custom('${J_DATUM()}') }} · {{ {'strom':'${t("Strom")}','gas':'${t("Gas")}','waermepumpe':'${t("Wärmepumpe")}'}.get(v.sparte, v.sparte) }} {{ (v.vertragsbeginn or '')[:4] }}: {{ v.anbieter }}{% else %}${t("keine offene Kündigungsfrist")}{% endif %}`,
      "mdi:calendar-alert", `{{ 'red' if (state_attr('${k}','tage')|int(999)) <= 42 else 'teal' }}`));
  }
  if (vt) {
    const jetzt = `{% set v = (state_attr('${vt}','vertraege') or []) | selectattr('vertragsbeginn','match', now().year|string) | list %}`;
    karten.push(mk(reg.bonus_offen || vt,
      `${jetzt}{{ '%.0f'|format(v|map(attribute='bonus_eur')|map('float', 0)|sum) }} € ${t("Bonus")}`,
      `${jetzt}{{ now().year }} · {{ v|selectattr('bonus_ausgezahlt_eur','number')|list|count }} ${t("von")} {{ v|count }} ${t("ausgezahlt")}`,
      "mdi:gift", "green",
      `${jetzt}{{ 'mdi:check' if v and (v|selectattr('bonus_ausgezahlt_eur','number')|list|count) == (v|count) else '' }}`));
  }

  const badges = sparten
    .filter((s) => reg[`${s.k}_preis_aktuell`])
    .map((s) => ({ type: "entity", entity: reg[`${s.k}_preis_aktuell`], show_state: true, color: s.farbe }));

  const sections = [{
    type: "grid", column_span: 4,
    cards: [
      { type: "heading", heading: t("Laufendes Jahr"), icon: "mdi:calendar-today", badges },
      ...(fehlend.length ? [hinweisFehlend(fehlend)] : []),
      ...kachelReihe(karten),
    ],
  }];

  /* Jahresdiagramme + Verträge */
  const jw = reg.jahreswerte;
  const jahre = Object.keys((((hass.states[jw] || {}).attributes || {}).jahre) || {});
  JAHRE_SPANNE = Math.min(5, Math.max(2, jahre.length));
  const heading = (heading, icon) => ({ type: "heading", heading, icon, tap_action: tap });
  if (apex && jw && sparten.length) {
    sections.push({ type: "grid", column_span: 1, cards: [heading(t("Kosten pro Jahr"), "mdi:finance"), kostenDiagramm(jw, sparten, reg)] });
    sections.push({ type: "grid", column_span: 1, cards: [heading(t("Preis pro kWh"), "mdi:chart-line"), preisDiagramm(jw, sparten, reg)] });
    sections.push({ type: "grid", column_span: 1, cards: [{ type: "heading", heading: t("Verbrauch pro Jahr"), icon: "mdi:chart-bar" }, verbrauchDiagramm(jw, sparten, pv)] });
  }
  if (vt && sparten.length && mushroom) {
    sections.push({
      type: "grid", column_span: 1,
      cards: [
        heading(t("Verträge"), "mdi:file-sign"),
        ...sparten.map((s) => vertragsKachel(vt, s, 0, nav)),
        { type: "heading", heading: t("Nächstes Jahr"), heading_style: "subtitle" },
        ...sparten.map((s) => vertragsKachel(vt, s, 1, nav)),
      ],
    });
  }

  /* Monat für Monat + PV-Bilanz */
  const monatsZaehler = ["netzbezug", "waermepumpe", "gas", "pv"]
    .map((k) => ZAEHLER.find((m) => m.k === k))
    .filter((m) => m && zaehler[m.k]);
  const bilanz = pv && reg.pv_amortisation;
  if (monatsZaehler.length && apex && jw) {
    sections.push({
      type: "grid", column_span: bilanz ? 3 : 4,
      cards: [
        { type: "heading", heading: t("Monat für Monat · dieses Jahr vs. Vorjahr"), icon: "mdi:calendar-compare" },
        ...monatsZaehler.map((m) => apexMonat(`${t(m.n)} (kWh)`, jw, m.k, m.c)),
      ],
    });
  }
  if (bilanz && apex) {
    sections.push({
      type: "grid", column_span: 1,
      cards: [heading(t("PV-Bilanz"), "mdi:solar-power-variant"), ...pvBilanz(reg.pv_amortisation, vt, nav, mushroom)],
    });
  }
  return sections;
}

class EnergieAuswertungStrategie extends HTMLElement {
  static async generate(config, hass) {
    sprache(hass);
    const warte = (tag) => customElements.whenDefined(tag);
    await Promise.race([
      Promise.all([warte("apexcharts-card"), warte("mushroom-template-card")]),
      // Karten aus dem Marketplace laden je nach Gerät mehrere Sekunden;
      // zu kurz gewartet erscheint fälschlich der Hinweis „Karten fehlen“
      new Promise((r) => setTimeout(r, 10000)),
    ]);
    const apex = !!customElements.get("apexcharts-card");
    const mushroom = !!customElements.get("mushroom-template-card");
    const fehlend = [...(apex ? [] : ["ApexCharts-Card"]), ...(mushroom ? [] : ["Mushroom"])];

    const haupt = hauptsensor(hass, config && config.entity);
    if (!haupt) {
      return {
        title: t("Energie"),
        views: [{ title: t("Übersicht"), cards: [{ type: "markdown", content: t("Die Integration **Energie-Auswertung** ist noch nicht eingerichtet.") }] }],
      };
    }
    const reg = registry(hass, haupt.device_id);
    const st = hass.states[haupt.entity_id];
    const zaehler = (st && st.attributes.zaehler_entitaeten) || {};
    const sparten = SPARTEN.filter((s) => reg[`${s.k}_kosten_jahr_prognose`]);
    const pv = !!reg.pv_autarkiegrad_jahr;

    /* --- Übersicht --- */
    // Pfad dieses Dashboards, damit Überschriften/Kacheln zum Tab „Verträge“ springen
    const basis = (typeof location !== "undefined" && location.pathname.split("/")[1]) || "";
    const nav = `/${basis}/vertraege`;
    const sections = uebersicht({ hass, reg, vt: haupt.entity_id, sparten, pv, mushroom, apex, fehlend, zaehler, nav });

    /* --- Verträge & Dokumente --- */
    const eingabe = ["vertrag_eintragen", "ist_wert_eintragen", "bonus_erhalten", "vertrag_gekuendigt"]
      .filter((a) => !hass.services || !hass.services[DOMAIN] || hass.services[DOMAIN][a])
      .map((a) => ({ type: "custom:energie-eingabe-card", aktion: a, grid_options: { columns: 12 } }));
    if (eingabe.length && eingabe[0].aktion === "vertrag_eintragen") eingabe[0].titel = t("Vertrag eintragen / ändern");
    const ps = reg.paperless_sync;
    if (ps) {
      const aktion = { action: "perform-action", perform_action: `${DOMAIN}.paperless_sync` };
      eingabe.unshift(mushroom
        ? {
          type: "custom:mushroom-template-card", entity: ps, icon: "mdi:file-sync-outline", primary: t("Tarife aus Paperless laden"),
          color: `{{ 'red' if state_attr('${ps}','ok') == false else ('orange' if (state_attr('${ps}','unvollstaendig') or [])|count > 0 else 'green') }}`,
          secondary: `{% set s = '${ps}' %}{% if has_value(s) %}{% if state_attr(s,'ok') == false %}${t("Fehler")}: {{ state_attr(s,'fehler') }}`
            + `{% else %}{{ as_timestamp(states(s))|timestamp_custom('${EN ? "%m/%d %H:%M" : "%d.%m. %H:%M"}') }} · {{ state_attr(s,'dokumente') }} ${t("Dokumente")}`
            + `{% set u = (state_attr(s,'unvollstaendig') or [])|count %}{% if u %} · {{ u }} ${t("unvollständig")}{% endif %}{% endif %}`
            + `{% else %}${t("noch nicht gelaufen")}{% endif %}`,
          tap_action: aktion, icon_tap_action: aktion, grid_options: { columns: 12 },
        }
        : {
          type: "tile", entity: ps, name: t("Tarife aus Paperless laden"), icon: "mdi:file-sync-outline",
          color: "green", tap_action: aktion, icon_tap_action: aktion, grid_options: { columns: 12 },
        });
    }
    eingabe.push({
      type: "markdown", grid_options: { columns: 12 },
      content: "<sub>" + t("Antippen öffnet das Formular → **Ausführen** speichert die Angaben in der Integration")
        + (ps ? t(" (bei Verträgen mit PDF auch in Paperless). Leere Felder bleiben unverändert. ")
          + t("Normalweg bleibt Paperless: PDF hochladen und Felder „Energie: …“ ausfüllen (inkl. Abschlag).") + "</sub>"
          : t(". Leere Felder bleiben unverändert.") + "</sub>"),
    });

    return {
      title: (config && config.title) || t("Energie"),
      views: [
        { title: t("Übersicht"), path: "uebersicht", icon: "mdi:chart-box", type: "sections", max_columns: 4, sections },
        {
          title: t("Verträge & Dokumente"), path: "vertraege", icon: "mdi:file-document-multiple", type: "sections", max_columns: 3,
          sections: [
            {
              type: "grid", column_span: 3,
              cards: [
                { type: "heading", heading: t("Anbieter & Preis über die Jahre"), icon: "mdi:timeline-clock-outline" },
                { type: "custom:energie-zeitstrahl-card", entity: haupt.entity_id, title: "", grid_options: { columns: "full" } },
              ],
            },
            {
              type: "grid", column_span: 2,
              cards: [
                {
                  type: "heading", heading: t("Dokumente & Konditionen pro Jahr"), icon: "mdi:file-document-multiple-outline",
                  badges: [{ type: "button", icon: "mdi:cursor-default-click-outline", text: t("Zeile antippen = Details") }],
                },
                { type: "custom:energie-zeitstrahl-card", entity: haupt.entity_id, ansicht: "kacheln", title: "", grid_options: { columns: "full" } },
              ],
            },
            {
              type: "grid", column_span: 1,
              cards: [{ type: "heading", heading: ps ? t("Paperless & Eingabe") : t("Eingabe"), icon: "mdi:pencil-plus" }, ...eingabe],
            },
          ],
        },
        ...(sparten.length ? [{
          title: t("Vergleich"), path: "vergleich", icon: "mdi:scale-balance", type: "sections", max_columns: 2,
          sections: [{
            type: "grid", column_span: 2,
            cards: [
              { type: "heading", heading: t("Angebot vergleichen"), icon: "mdi:scale-balance" },
              { type: "custom:energie-vergleich-card", entity: haupt.entity_id, grid_options: { columns: "full" } },
            ],
          }],
        }] : []),
      ],
    };
  }
}

/* ---------- Englische Texte (Schlüssel = deutscher Text) ---------- */

const EN_TEXTE = {
  " (bei Verträgen mit PDF auch in Paperless). Leere Felder bleiben unverändert. ": " (for contracts with a PDF also in Paperless). Empty fields stay unchanged. ",
  "* Prognose laufendes Jahr · ~ Schätzung aus Vertrag · ● Anbieterwechsel": "* forecast current year · ~ estimate from contract · ● change of supplier",
  ". Leere Felder bleiben unverändert.": ". Empty fields stay unchanged.",
  "AP": "price",
  "Abbrechen": "Cancel",
  "Abrechnung": "Bill",
  "Abschlag": "instalment",
  "Aktion {a} gibt es nicht.": "Action {a} does not exist.",
  "Anbieter & Dokumente über die Jahre": "Suppliers & documents over the years",
  "Anbieter & Preis über die Jahre": "Suppliers & price over the years",
  "Annahme": "Estimate",
  "kWh/Jahr": "kWh/year",
  "€/Monat": "€/month",
  "Adresse": "Address",
  "Bitte eine gültige Adresse eintragen, z. B. https://…": "Please enter a valid address, e.g. https://…",
  "Eigene Links": "Your links",
  "Fertig": "Done",
  "Hinzufügen": "Add",
  "Link entfernen": "Remove link",
  "Name": "Name",
  "Angebot": "Offer",
  "Angebot vergleichen": "Compare an offer",
  "Angebot {b} günstiger": "offer {b} cheaper",
  "Angebot {b} teurer": "offer {b} more expensive",
  "Arbeitspreis eintragen": "enter the unit price",
  "dynamisch, Stundenpreis": "dynamic, hourly price",
  "{n} Std. ohne Preis": "{n} h without a price",
  "Bitte den Jahresverbrauch eintragen.": "Please enter the annual consumption.",
  "Kosten für 12 Monate mit {k} kWh. Preise brutto eingeben. Einen Bonus gibt es meist nur im ersten Jahr. Das Angebot wird nicht gespeichert.":
    "Cost for 12 months at {k} kWh. Enter prices including tax. A bonus usually applies to the first year only. The offer is not saved.",
  "Vergleich": "Compare",
  "ab {d}": "from {d}",
  "gleich teuer": "same cost",
  "läuft": "current",
  "mit Bonus": "with bonus",
  "ohne Bonus": "without bonus",
  "Voraussichtlich": "Expected",
  "Nachzahlung": "back payment",
  "Guthaben": "credit",
  "mit Bonus: {b}": "with bonus: {b}",
  "passender Abschlag {b}": "suitable instalment {b}",
  "Anteil Stromkosten": "share of electricity cost",
  "Antippen öffnet das Formular → **Ausführen** speichert die Angaben in der Integration": "Tap to open the form → **Perform action** saves the data in the integration",
  "Arbeitspreis": "Unit price",
  "Autarkie": "Self-sufficiency",
  "Bilanz": "Balance",
  "Bilanz (Ist)": "Balance (actual)",
  "Bonus": "Bonus",
  "Buttons öffnen das PDF in Paperless": "Buttons open the PDF in Paperless",
  "Die Integration **Energie-Auswertung** ist noch nicht eingerichtet.": "The **Energie-Auswertung** integration is not set up yet.",
  "Diese Aktion braucht keine Eingaben.": "This action needs no input.",
  "Dokumente": "documents",
  "Dokumente & Konditionen pro Jahr": "Documents & terms per year",
  "Dokumente fehlen": "Documents missing",
  "EEG-Abrechnung": "Feed-in statement",
  "Effektiver Preis (ct/kWh)": "Effective price (ct/kWh)",
  "Eigenverbrauch": "self-consumption",
  "Eingabe": "Input",
  "Energie": "Energy",
  "Energie-Auswertung ist nicht eingerichtet": "Energie-Auswertung is not set up",
  "Energiekosten": "Energy costs",
  "Entität {e} nicht gefunden": "Entity {e} not found",
  "Ertrag": "Return",
  "Fehler": "Error",
  "Frist": "Deadline",
  "Für dieses Dashboard fehlen Karten:": "This dashboard is missing cards:",
  "Gas": "Gas",
  "Gespeichert.": "Saved.",
  "Bestehender Vertrag {a} ({b}): Die Werte sind vorausgefüllt. Ändere nur, was neu ist.": "Existing contract {a} ({b}): the values are filled in. Only change what is new.",
  "Bestehende Abrechnung {a}: Die Werte sind vorausgefüllt. Beim Speichern wird sie ersetzt.": "Existing bill {a}: the values are filled in. Saving replaces it.",
  "Vertrag {a} ({b}): Bonus bereits eingetragen, die Werte sind vorausgefüllt.": "Contract {a} ({b}): bonus already entered, the values are filled in.",
  "Vertrag {a} ({b})": "Contract {a} ({b})",
  "Gewinnschwelle": "Break-even",
  "Grundpreis": "Standing charge",
  "Hinweis": "Note",
  "Installiere sie über HACS (Frontend) und lade die Seite neu. Danach das Dashboard erneut öffnen.": "Install them via the Marketplace (HACS, frontend) and reload the page. Then open the dashboard again.",
  "Investition fehlt": "Investment missing",
  "Kaufpreis vs. Ertrag (€)": "Purchase price vs. return (€)",
  "Kosten": "Cost",
  "Kosten effektiv (€) · aktuelles Jahr = Prognose": "Effective cost (€) · current year = forecast",
  "Kosten pro Jahr": "Cost per year",
  "Kündigung": "Cancellation",
  "Laufendes Jahr": "Current year",
  "Laufzeit": "Term",
  "M": "mo",
  "Monat": "month",
  "Monat für Monat · dieses Jahr vs. Vorjahr": "Month by month · this year vs. last year",
  "Noch keine Verträge eingetragen.": "No contracts entered yet.",
  "Normalweg bleibt Paperless: PDF hochladen und Felder „Energie: …“ ausfüllen (inkl. Abschlag).": "The usual way is Paperless: upload the PDF and fill in the “Energie: …” fields (incl. instalment).",
  "Nächstes Jahr": "Next year",
  "PV-Anlage": "PV system",
  "PV-Bilanz": "PV balance",
  "Paperless & Eingabe": "Paperless & input",
  "Preis pro kWh": "Price per kWh",
  "Prognose": "forecast",
  "Rechnung": "Bill",
  "Rechnung fehlt": "Bill missing",
  "Rechnung in Paperless öffnen": "Open bill in Paperless",
  "Schlussrechnung kommt {j}": "Final bill comes in {j}",
  "Speichern": "Save",
  "Strom": "Electricity",
  "Tage": "days",
  "Tarife aus Paperless laden": "Load tariffs from Paperless",
  "Verbrauch": "Consumption",
  "Verbrauch pro Jahr": "Consumption per year",
  "Vertrag": "Contract",
  "Vertrag eintragen / ändern": "Enter / edit contract",
  "Vertrag fehlt in Paperless": "Contract missing in Paperless",
  "Vertrag in Paperless öffnen": "Open contract in Paperless",
  "Verträge": "Contracts",
  "Verträge & Dokumente": "Contracts & documents",
  "Vorjahr": "last year",
  "Werte nur von Hand eingetragen, kein PDF": "Values entered by hand, no PDF",
  "Wärmepumpe": "Heat pump",
  "Zeile antippen = Details": "Tap a row = details",
  "amortisiert": "paid back",
  "ausgezahlt": "paid out",
  "bis": "until",
  "bis heute": "until today",
  "bisher": "so far",
  "davon EEG": "of which feed-in tariff",
  "dieses Jahr": "this year",
  "effektiv": "effective",
  "effektiver Preis inkl. Grundpreis & Bonus:": "effective price incl. standing charge & bonus:",
  "eingespeist": "fed in",
  "vergütet": "remunerated",
  "Eigenverbrauchsvergütung": "Self-consumption payment",
  "erhalten": "received",
  "fehlt": "missing",
  "fehlt noch": "still missing",
  "gekündigt": "cancelled",
  "gelb": "yellow",
  "gespart": "saved",
  "günstig": "cheap",
  "im Plus ca.": "in profit approx.",
  "seit ca.": "since approx.",
  "jetzt": "now",
  "keine offene Kündigungsfrist": "no open notice deadline",
  "kommt": "upcoming",
  "kündigen bis": "cancel by",
  "noch kein Vertrag": "no contract yet",
  "noch nicht gelaufen": "not run yet",
  "offen": "open",
  "selbst genutzt": "self-consumed",
  "teilweise / von Hand": "partial / by hand",
  "teuer": "expensive",
  "unvollständig": "incomplete",
  "vollständig": "complete",
  "von": "of",
  "von Hand": "by hand",
  "vor Bonus": "before bonus",
  "{n} Tage": "{n} days",
  "Übersicht": "Overview",
  "Netzbezug": "Grid import",
  "Einspeisung": "Grid export",
  "PV-Erzeugung": "PV generation",
  "Schätzung aus Vertrag": "estimate from contract",
  "Verbrauch (kWh) · Strom/PV links · Gas rechts": "Consumption (kWh) · electricity/PV left · gas right",
  "Verbrauch (kWh)": "Consumption (kWh)",
  "Vertrag eintragen": "Enter contract",
  "Ist-Wert eines Jahres eintragen": "Enter actual values for a year",
  "Bonus erhalten": "Bonus received",
  "Vertrag gekündigt": "Contract cancelled",
  "Vertrag löschen": "Delete contract",
  "Paperless-Felder anlegen": "Create Paperless fields",
};

/* ---------- Registrierung ---------- */

const definiere = (name, cls) => {
  if (!customElements.get(name)) customElements.define(name, cls);
};
definiere("energie-zeitstrahl-card", EnergieZeitstrahlCard);
definiere("energie-eingabe-card", EnergieEingabeCard);
definiere("energie-vergleich-card", EnergieVergleichCard);
definiere("ll-strategy-dashboard-energie-auswertung", EnergieAuswertungStrategie);

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "energie-zeitstrahl-card")) {
  window.customCards.push(
    { type: "energie-zeitstrahl-card", name: "Energie-Zeitstrahl", description: "Anbieter, Preise und Dokumente pro Jahr (Energie-Auswertung)" },
    { type: "energie-eingabe-card", name: "Energie-Eingabe", description: "Formular für eine Aktion der Energie-Auswertung" },
    { type: "energie-vergleich-card", name: "Energie-Vergleich", description: "Angebot mit den eigenen Verträgen vergleichen (Energie-Auswertung)" },
  );
}
window.customStrategies = window.customStrategies || [];
if (!window.customStrategies.some((s) => s.type === "energie-auswertung")) {
  window.customStrategies.push({
    type: "energie-auswertung",
    strategyType: "dashboard",
    name: "Energie-Auswertung",
    description: "Kosten, Verbrauch, Verträge und Dokumente aus der Integration Energie-Auswertung",
  });
}
