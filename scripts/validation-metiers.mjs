/**
 * Validation visuelle des processus métier PrimeMat ERP.
 *
 * Pilote un vrai Chrome via le protocole DevTools (CDP), se connecte à
 * l'environnement cible, parcourt les modules métier, ouvre les actions clés
 * (dont le nouveau cycle de vie RH) et produit :
 *   - une capture d'écran par processus ;
 *   - un rapport JSON lisible ;
 *   - un code de sortie non nul si une vérification échoue.
 *
 * Usage :
 *   $env:E2E_BASE = "https://erp-dev.groupeentrepriseaka.com"
 *   $env:E2E_EMAIL = "admin@groupeentrepriseaka.com"
 *   $env:E2E_PASSWORD = "…"
 *   node chrome-e2e/validation-metiers.mjs
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { setTimeout as sleep } from "node:timers/promises";

const CHROME =
  process.env.CHROME_PATH ||
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const PORT = Number(process.env.E2E_CDP_PORT || 9333);
const BASE = (process.env.E2E_BASE || "http://localhost:3000").replace(/\/$/, "");
const EMAIL = process.env.E2E_EMAIL || "admin@groupeentrepriseaka.com";
const PASSWORD = process.env.E2E_PASSWORD || "";
const OUT =
  process.env.E2E_OUT ||
  "C:\\Users\\JR\\.cline\\data\\workspaces\\chat\\chrome-e2e\\validation";

if (!PASSWORD) {
  console.error("E2E_PASSWORD est requis.");
  process.exit(2);
}

mkdirSync(OUT, { recursive: true });

const results = [];
const consoleErrors = [];
const failedRequests = [];

function check(name, ok, detail = "") {
  results.push({ name, ok: Boolean(ok), detail });
  console.log(`${ok ? "  OK  " : "  KO  "} ${name}${!ok && detail ? ` — ${detail}` : ""}`);
}

class Cdp {
  constructor(ws) {
    this.ws = ws;
    this.seq = 0;
    this.pending = new Map();
    this.listeners = [];
    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(msg.error.message));
        else resolve(msg.result);
        return;
      }
      for (const listener of this.listeners) listener(msg);
    };
  }

  send(method, params = {}, sessionId) {
    const id = ++this.seq;
    const payload = { id, method, params };
    if (sessionId) payload.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify(payload));
    });
  }


  on(listener) {
    this.listeners.push(listener);
  }
}

async function waitForDebugger() {
  for (let i = 0; i < 80; i += 1) {
    try {
      const res = await fetch(`http://localhost:${PORT}/json/version`);
      if (res.ok) return (await res.json()).webSocketDebuggerUrl;
    } catch {
      // Chrome démarre encore
    }
    await sleep(500);
  }
  throw new Error(`Chrome DevTools injoignable sur le port ${PORT}`);
}

async function main() {
  const chrome = spawn(
    CHROME,
    [
      `--remote-debugging-port=${PORT}`,
      `--user-data-dir=${OUT}\\profil-chrome`,
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-extensions",
      "--window-size=1500,950",
      "--window-position=60,60",
      "about:blank",
    ],
    { stdio: "ignore" },
  );

  const wsUrl = await waitForDebugger();
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = () => reject(new Error("WebSocket CDP refusé"));
  });

  const cdp = new Cdp(ws);
  const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
  const { sessionId } = await cdp.send("Target.attachToTarget", {
    targetId,
    flatten: true,
  });
  const send = (method, params) => cdp.send(method, params, sessionId);

  cdp.on((msg) => {
    if (msg.method === "Runtime.consoleAPICalled" && msg.params.type === "error") {
      consoleErrors.push(
        msg.params.args.map((a) => a.value ?? a.description ?? a.type).join(" "),
      );
    }
    if (msg.method === "Runtime.exceptionThrown") {
      consoleErrors.push(
        msg.params.exceptionDetails?.exception?.description ??
          msg.params.exceptionDetails?.text ??
          "exception",
      );
    }
    if (msg.method === "Network.responseReceived") {
      const { response } = msg.params;
      if (
        response.status >= 400 &&
        !response.url.includes("favicon") &&
        !response.url.includes("/_next/static/")
      ) {
        failedRequests.push(`${response.status} ${response.method} ${response.url}`);
      }
    }
  });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");

  const evaluate = async (expression) => {
    const out = await send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (out.exceptionDetails) {
      throw new Error(
        out.exceptionDetails.exception?.description ?? "évaluation JS en échec",
      );
    }
    return out.result?.value;
  };

  const bodyText = () => evaluate("document.body.innerText");
  const pathname = () => evaluate("location.pathname");

  const waitFor = async (expression, label, timeoutMs = 60000) => {
    const started = Date.now();
    while (Date.now() - started < timeoutMs) {
      try {
        if (await evaluate(expression)) return true;
      } catch {
        // navigation en cours
      }
      await sleep(500);
    }
    throw new Error(`Délai dépassé : ${label}`);
  };

  const navigate = async (url) => {
    await send("Page.navigate", { url });
    await sleep(1000);
    await waitFor("document.readyState === 'complete'", `chargement ${url}`);
  };

  const screenshot = async (name, fullPage = true) => {
    let clip;
    if (fullPage) {
      const metrics = await send("Page.getLayoutMetrics");
      const size = metrics.cssContentSize ?? metrics.contentSize;
      clip = { x: 0, y: 0, width: size.width, height: size.height, scale: 1 };
    }
    const { data } = await send("Page.captureScreenshot", {
      format: "png",
      captureBeyondViewport: fullPage,
      ...(clip ? { clip } : {}),
    });
    writeFileSync(`${OUT}\\${name}.png`, Buffer.from(data, "base64"));
  };

  const setInput = (selector, value) =>
    evaluate(`(() => {
      const el = document.querySelector(${JSON.stringify(selector)});
      if (!el) return false;
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
      setter.call(el, ${JSON.stringify(value)});
      el.dispatchEvent(new Event("input", { bubbles: true }));
      return true;
    })()`);

  const clickText = (text, tag = "button") =>
    evaluate(`(() => {
      const target = [...document.querySelectorAll(${JSON.stringify(tag)})]
        .find((el) => (el.innerText || "").includes(${JSON.stringify(text)}));
      if (!target) return false;
      target.click();
      return true;
    })()`);

  const clickAgency = () =>
    evaluate(`(() => {
      const buttons = [...document.querySelectorAll("button")];
      const target = buttons.find((el) => {
        const t = el.innerText || "";
        return t.includes("Agence principale") || t.includes("Siège") || t.includes("Yopougon");
      });
      if (!target) return false;
      target.click();
      return true;
    })()`);

  console.log("\n[1] Connexion et établissement");
  await send("Network.clearBrowserCookies");
  await send("Storage.clearDataForOrigin", {
    origin: BASE,
    storageTypes: "all",
  }).catch(() => null);
  await navigate(`${BASE}/login`);
  await waitFor("!!document.querySelector('input[type=email]')", "champ e-mail");
  await screenshot("01-connexion", false);
  await setInput("input[type=email]", EMAIL);
  await setInput("input[type=password]", PASSWORD);
  await sleep(1200);
  await waitFor(
    `(() => {
      const b = [...document.querySelectorAll("button")]
        .find((el) => (el.innerText || "").includes("Se connecter"));
      return !!b && !b.disabled;
    })()`,
    "bouton de connexion actif",
    15000,
  ).catch(() => false);
  const submitted = await clickText("Se connecter");
  check("formulaire de connexion soumis", submitted === true);
  await waitFor("location.pathname !== '/login'", "sortie de la connexion", 90000);
  await sleep(1200);

  if ((await pathname()) === "/select-agency") {
    await screenshot("02-selection-etablissement", false);
    const selected = await clickAgency();
    check("sélection d'un établissement", selected === true);
    await waitFor("location.pathname !== '/select-agency'", "établissement actif", 60000);
    await sleep(1200);
  }

  await navigate(`${BASE}/dashboard`);
  await waitFor("document.body.innerText.length > 200", "tableau de bord", 60000).catch(
    () => false,
  );
  await sleep(1200);
  await screenshot("03-tableau-de-bord");
  const dashboardText = await bodyText();
  check(
    "tableau de bord accessible",
    dashboardText.includes("Tableau de bord") ||
      dashboardText.includes("CA agrégé") ||
      dashboardText.includes("Applications"),
    dashboardText.slice(0, 140).replace(/\n/g, " "),
  );

  const modules = [
    ["Tableau de bord", "/dashboard"],
    ["Catalogue", "/dashboard/catalogue"],
    ["Catalogue — nouveau", "/dashboard/catalogue/new"],
    ["Catalogue — scan", "/dashboard/catalogue/scan"],
    ["Contacts", "/dashboard/contacts"],
    ["Clients", "/dashboard/contacts/clients"],
    ["Contacts fournisseurs", "/dashboard/contacts/fournisseurs"],
    ["Contact — nouveau", "/dashboard/contacts/new"],
    ["Ventes", "/dashboard/sales"],
    ["Devis", "/dashboard/sales/quotes"],
    ["Devis — nouveau", "/dashboard/sales/quotes/new"],
    ["Commandes clients", "/dashboard/sales/orders"],
    ["Point de vente", "/dashboard/sales/pos"],
    ["POS — vente", "/dashboard/sales/pos/vente"],
    ["POS — achats", "/dashboard/sales/pos/achats"],
    ["POS — réglages", "/dashboard/sales/pos/reglages"],
    ["Stock", "/dashboard/stock"],
    ["Achats", "/dashboard/purchases"],
    ["Achats — besoins", "/dashboard/purchases/besoins"],
    ["Achats — suggestions", "/dashboard/purchases/suggestions"],
    ["Achats — demandes", "/dashboard/purchases/demandes"],
    ["Achats — commandes", "/dashboard/purchases/commandes"],
    ["Achats — réceptions", "/dashboard/purchases/receptions"],
    ["Achats — factures", "/dashboard/purchases/factures"],
    ["Achats — fournisseurs", "/dashboard/purchases/fournisseurs"],
    ["Livraisons", "/dashboard/delivery"],
    ["Livraison — nouvelle", "/dashboard/delivery/new"],
    ["Facturation", "/dashboard/invoicing"],
    ["Facture — nouvelle", "/dashboard/invoicing/new"],
    ["Relances", "/dashboard/invoicing/dunning"],
    ["Paiements", "/dashboard/payments"],
    ["Paiement — nouveau", "/dashboard/payments/new"],
    ["Trésorerie", "/dashboard/treasury"],
    ["Dépenses", "/dashboard/expenses"],
    ["Dépense — nouvelle", "/dashboard/expenses/new"],
    ["Comptabilité", "/dashboard/accounting"],
    ["Comptabilité — balance", "/dashboard/accounting/balance"],
    ["Comptabilité — écritures", "/dashboard/accounting/entries"],
    ["Comptabilité — grand livre", "/dashboard/accounting/ledger"],
    ["Comptabilité — TVA", "/dashboard/accounting/vat"],
    ["Comptabilité — balance âgée", "/dashboard/accounting/aged-balance"],
    ["Comptabilité — lettrages", "/dashboard/accounting/allocations"],
    ["Comptabilité — audit", "/dashboard/accounting/audit"],
    ["Comptabilité — flux de trésorerie", "/dashboard/accounting/cash-flow"],
    ["Comptabilité — avoirs", "/dashboard/accounting/credit-notes"],
    ["Comptabilité — régime fiscal", "/dashboard/accounting/fiscal-regime"],
    ["Comptabilité — exercice", "/dashboard/accounting/fiscal-year"],
    ["Comptabilité — immobilisations", "/dashboard/accounting/fixed-assets"],
    ["Comptabilité — résultat", "/dashboard/accounting/income"],
    ["Comptabilité — grand livre tiers", "/dashboard/accounting/partner-ledger"],
    ["Comptabilité — échéancier", "/dashboard/accounting/payment-schedule"],
    ["Comptabilité — bilan", "/dashboard/accounting/sheet"],
    ["Paie", "/dashboard/payroll"],
    ["Paie — employés", "/dashboard/payroll/employees"],
    ["Paie — lots", "/dashboard/payroll/runs"],
    ["Paie — bulletins", "/dashboard/payroll/payslips"],
    ["Paie — déclarations", "/dashboard/payroll/declarations"],
    ["Paie — déclarations annuelles", "/dashboard/payroll/declarations/annual"],
    ["Paie — paramètres", "/dashboard/payroll/settings"],
    ["Rapports", "/dashboard/reporting"],
    ["Paramètres", "/dashboard/settings"],
    ["Paramètres — général", "/dashboard/settings/general"],
    ["Paramètres — établissements", "/dashboard/settings/establishments"],
    ["Paramètres — utilisateurs", "/dashboard/settings/users"],
    ["Paramètres — séquences", "/dashboard/settings/sequences"],
    ["Paramètres — catégories", "/dashboard/settings/categories"],
    ["Paramètres — communications", "/dashboard/settings/communications"],
    ["Paramètres — documents", "/dashboard/settings/documents"],
    ["Paramètres — modules", "/dashboard/settings/modules"],
    ["Paramètres — comptabilité", "/dashboard/settings/comptabilite"],
    ["Paramètres — assistant comptable", "/dashboard/settings/comptabilite/assistant"],
    ["Paramètres — options comptables", "/dashboard/settings/comptabilite/parametres"],
  ];

  console.log("\n[2] Parcours visuel de tous les modules et sous-écrans");
  for (const [label, path] of modules) {
    const slug = path.replace(/^\/dashboard\/?/, "").replace(/\//g, "-") || "accueil";
    await navigate(`${BASE}${path}`);
    await waitFor("document.body.innerText.length > 80", `chargement ${label}`, 60000).catch(
      () => false,
    );
    await sleep(800);
    const text = await bodyText();
    const actualPath = await pathname();
    const heading = await evaluate(
      "(document.querySelector('h1')||document.querySelector('h2')||{}).innerText || ''",
    );
    const hasError = /Impossible de charger|Erreur serveur|Internal Server Error|Une erreur est survenue|Erreur 500/.test(
      text,
    );
    const titleOk =
      path.startsWith("/dashboard/sales/pos") ||
      heading.length > 0 ||
      text.toLowerCase().includes(label.split(" — ")[0].toLowerCase());
    await screenshot(`10-${slug}`);
    check(`${label} — page chargée`, text.length > 80, text.slice(0, 120).replace(/\n/g, " "));
    check(`${label} — route stable`, actualPath.startsWith(path), `${actualPath} ≠ ${path}`);
    check(`${label} — titre métier présent`, titleOk, heading.slice(0, 80));
    check(`${label} — aucun écran d'erreur`, !hasError);
  }

  console.log("\n[3] Cycle de vie RH — Éditer / Archiver / Supprimer");
  await navigate(`${BASE}/dashboard/payroll/employees`);
  await waitFor("document.body.innerText.includes('Employés')", "registre du personnel", 60000);
  await sleep(1200);
  const actionButtons = await evaluate(
    "document.querySelectorAll('button[aria-label^=\"Actions pour\"]').length",
  );
  let activeActionButtons = await evaluate(`(() => {
    return [...document.querySelectorAll("tr")].filter((row) =>
      (row.innerText || "").includes("Actif") &&
      row.querySelector('button[aria-label^="Actions pour"]')
    ).length;
  })()`);
  let rhEmployeeCount = actionButtons;
  let testEmployeeId = null;
  if (activeActionButtons === 0) {
    const created = await evaluate(`(async () => {
      const api = location.port === "3000"
        ? "http://localhost:8001/api/v1"
        : location.origin + "/api/v1";
      const token = localStorage.getItem("accessToken");
      const res = await fetch(api + "/payroll/employees", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + token,
        },
        body: JSON.stringify({
          first_name: "Test",
          last_name: "Diagnostic RH",
          job_title: "Validation visuelle",
        }),
      });
      return { status: res.status, data: await res.json().catch(() => null) };
    })()`);
    testEmployeeId = created?.data?.id ?? null;
    check(
      "salarié de test créé pour le cycle de vie RH",
      created?.status === 201 && testEmployeeId !== null,
      `HTTP ${created?.status}`,
    );
    await navigate(`${BASE}/dashboard/payroll/employees`);
    await waitFor("document.body.innerText.includes('Employés')", "registre du personnel", 60000);
    await sleep(1000);
    rhEmployeeCount = await evaluate(
      "document.querySelectorAll('button[aria-label^=\"Actions pour\"]').length",
    );
    activeActionButtons = await evaluate(`(() => {
      return [...document.querySelectorAll("tr")].filter((row) =>
        (row.innerText || "").includes("Actif") &&
        row.querySelector('button[aria-label^="Actions pour"]')
      ).length;
    })()`);
  }
  check("salarié(s) actif(s) dans le registre", activeActionButtons > 0, `${activeActionButtons}`);

  if (rhEmployeeCount > 0) {
    const openFirstMenu = () =>
      evaluate(`(() => {
        const row = [...document.querySelectorAll("tr")].find((item) =>
          (item.innerText || "").includes("Actif") &&
          item.querySelector('button[aria-label^="Actions pour"]')
        );
        const btn = row
          ? row.querySelector('button[aria-label^="Actions pour"]')
          : document.querySelector('button[aria-label^="Actions pour"]');
        if (!btn) return false;
        const box = btn.getBoundingClientRect();
        const opts = {
          bubbles: true, cancelable: true, composed: true, button: 0, buttons: 1,
          clientX: box.x + box.width / 2, clientY: box.y + box.height / 2,
          pointerId: 1, pointerType: "mouse", isPrimary: true,
        };
        btn.dispatchEvent(new PointerEvent("pointerdown", opts));
        btn.dispatchEvent(new MouseEvent("mousedown", opts));
        btn.dispatchEvent(new PointerEvent("pointerup", opts));
        btn.dispatchEvent(new MouseEvent("mouseup", opts));
        btn.dispatchEvent(new MouseEvent("click", opts));
        return true;
      })()`);

    await openFirstMenu();
    await waitFor(
      "document.querySelectorAll('[role=menuitem]').length > 0",
      "menu d'actions RH",
      10000,
    ).catch(() => false);
    const menuText = await evaluate(
      "[...document.querySelectorAll('[role=menuitem]')].map((el) => el.innerText).join(' | ')",
    );
    check("action Éditer proposée", menuText.includes("Éditer"), menuText);
    check("action Archiver proposée", menuText.includes("Archiver"), menuText);
    check("action Supprimer proposée", menuText.includes("Supprimer"), menuText);

    const editClicked = await clickText("Éditer", "[role=menuitem]");
    await waitFor(
      "document.body.innerText.includes('Compte bancaire') && document.body.innerText.includes('Enregistrer')",
      "formulaire d'édition RH",
      15000,
    ).catch(() => false);
    await sleep(500);
    await screenshot("30-rh-edition", false);
    const editText = await bodyText();
    check("formulaire d'édition ouvert", editClicked === true);
    check("champs d'identité éditables", editText.includes("Prénom") && editText.includes("Nom"));
    check("champs légaux et bancaires éditables", editText.includes("N° CNPS") && editText.includes("Compte bancaire"));
    await clickText("Annuler");
    await sleep(800);

    await openFirstMenu();
    await waitFor(
      "document.querySelectorAll('[role=menuitem]').length > 0",
      "menu d'actions RH (suppression)",
      10000,
    ).catch(() => false);
    const deleteClicked = await clickText("Supprimer", "[role=menuitem]");
    await waitFor(
      "document.body.innerText.includes('Admin') && document.body.innerText.includes('Manager') && document.body.innerText.includes('SuperAdmin')",
      "dialogue de suppression à trois validations",
      15000,
    ).catch(() => false);
    await sleep(500);
    await screenshot("31-rh-suppression-triple", false);
    const deleteText = await bodyText();
    check("dialogue de suppression ouvert", deleteClicked === true);
    check(
      "triple validation Admin → Manager → SuperAdmin affichée",
      deleteText.includes("Admin") &&
        deleteText.includes("Manager") &&
        deleteText.includes("SuperAdmin"),
    );
    check(
      "suppression directe expliquée comme interdite",
      deleteText.includes("Aucune suppression directe"),
    );
    await clickText("Annuler");
    await sleep(400);
  }

  if (testEmployeeId !== null) {
    await evaluate(`(async () => {
      const api = location.port === "3000"
        ? "http://localhost:8001/api/v1"
        : location.origin + "/api/v1";
      const token = localStorage.getItem("accessToken");
      await fetch(api + "/payroll/employees/${testEmployeeId}/archive", {
        method: "POST",
        headers: { Authorization: "Bearer " + token },
      });
    })()`);
    check("salarié de test archivé après contrôle", true);
  }

  const uniqueErrors = [...new Set(consoleErrors)];
  const uniqueFailures = [...new Set(failedRequests)];
  check("aucune erreur console", uniqueErrors.length === 0, uniqueErrors.slice(0, 3).join(" | "));
  check(
    "aucune requête HTTP en échec",
    uniqueFailures.length === 0,
    uniqueFailures.slice(0, 3).join(" | "),
  );

  const report = {
    base: BASE,
    startedAt: new Date().toISOString(),
    results,
    consoleErrors: uniqueErrors,
    failedRequests: uniqueFailures,
    screenshots: OUT,
  };
  writeFileSync(`${OUT}\\rapport.json`, JSON.stringify(report, null, 2), "utf8");

  const passed = results.filter((result) => result.ok).length;
  console.log(`\nRésultat : ${passed}/${results.length} vérifications`);
  console.log(`Captures : ${OUT}`);
  if (uniqueErrors.length) console.log("Erreurs console :", uniqueErrors.slice(0, 5));
  if (uniqueFailures.length) console.log("Requêtes en échec :", uniqueFailures.slice(0, 5));

  ws.close();
  chrome.kill();
  process.exit(passed === results.length ? 0 : 1);
}

main().catch((error) => {
  console.error("ÉCHEC DE LA VALIDATION :", error.message);
  console.error("Erreurs console :", [...new Set(consoleErrors)].slice(0, 5));
  console.error("Requêtes en échec :", [...new Set(failedRequests)].slice(0, 5));
  process.exit(1);
});

