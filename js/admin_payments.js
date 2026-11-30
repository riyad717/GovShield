/* GovShield – Admin: payment details in one window (additive).
   Opens from a row in the Payments tab and shows the payment, the payer's record, the payer's
   other payments and applications, the linked application, and the invoice or receipt to download.
   Uses only /api/admin/payments/* and the existing admin session. Loaded after admin.js. */

// same look as the citizen's receipt and invoice (copied so the admin page does not load the citizen scripts)
const ADM_DOC_CSS = `
@keyframes admDocRise{from{opacity:0;transform:translateY(18px) scale(.98)}to{opacity:1;transform:none}}
.adm-doc-page{margin:0;min-height:100vh;box-sizing:border-box;padding:40px 16px;font-family:Inter,"Segoe UI",system-ui,Arial,sans-serif;background:radial-gradient(900px 480px at 0% -10%,#bae6fd55,transparent 60%),#f1f6fb}
.adm-doc{position:relative;max-width:640px;margin:0 auto;background:#fff;color:#0f172a;border-radius:24px;overflow:hidden;border:1px solid rgba(148,163,184,.28);box-shadow:0 30px 60px -24px rgba(8,47,73,.35);animation:admDocRise .7s cubic-bezier(.2,.7,.2,1) both}
.adm-doc-demo{padding:10px 16px;text-align:center;font-size:12px;font-weight:700;letter-spacing:.05em;color:#854d0e;background:#fef3c7}
.adm-doc-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:26px 28px;color:#fff;background:linear-gradient(135deg,#082f49 0%,#0b4a72 50%,#0369a1 100%)}
.adm-doc-brand{font-size:19px;font-weight:800}
.adm-doc-title{font-size:11px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:#e0f2fe;padding:7px 14px;border-radius:999px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22)}
.adm-doc-hero{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;padding:26px 28px;background:linear-gradient(180deg,#f0f9ff 0%,#ffffff 100%);border-bottom:1px solid #e2e8f0}
.adm-doc-label{display:block;margin-bottom:6px;font-size:12px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:#64748b}
.adm-doc-amount{display:block;font-size:36px;font-weight:800;letter-spacing:-.02em;color:#0b3450;font-variant-numeric:tabular-nums}
.adm-doc-stamp{padding:8px 16px;border-radius:999px;font-size:13px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#065f46;background:#d1fae5;border:1px solid #6ee7b7}
.adm-doc-table{width:100%;border-collapse:collapse;font-size:14px}
.adm-doc-table th,.adm-doc-table td{padding:14px 28px;text-align:left;vertical-align:middle;border-bottom:1px solid #eef2f7}
.adm-doc-table th{width:40%;font-size:11.5px;font-weight:600;letter-spacing:.07em;text-transform:uppercase;color:#64748b;background:#fbfdff}
.adm-doc-table td{font-weight:500;word-break:break-word;font-variant-numeric:tabular-nums}
.adm-doc-foot{padding:16px 28px;font-size:12px;line-height:1.7;color:#64748b;background:#f8fafc;border-top:1px solid #eef2f7}
@media print{.adm-doc{box-shadow:none;animation:none;border-radius:0}.adm-doc-page{background:#fff;padding:0}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}`;

function admPayRow(label, value) {
    return "<tr><th>" + escapeHtml(label) + "</th><td>" + escapeHtml(value || "-") + "</td></tr>";
}

/* The invoice or receipt as a standalone HTML page. */
function admDocHtml(doc) {
    const isInvoice = doc.kind === "invoice";
    const rows = isInvoice
        ? [["Invoice no.", doc.invoiceNo], ["Date and time", doc.date], ["Application ID", doc.applicationId],
           ["Service", doc.service], ["Applicant name", doc.applicantName], ["NID (masked)", doc.nidMasked],
           ["Item", doc.item], ["Payment method", doc.method], ["Transaction ID", doc.transactionId], ["Status", doc.status]]
        : [["Receipt no.", doc.receiptNo], ["Date and time", doc.date], ["Payer name", doc.payerName],
           ["NID (masked)", doc.payerNid], ["Payment for", doc.type], ["Reference no.", doc.reference],
           ["Method", doc.method], ["Status", doc.status]];
    const title = isInvoice ? "Invoice" : "Money Receipt";
    const demo = isInvoice ? "DEMO INVOICE · Simulated payment · No real money was transferred"
                           : "DEMO RECEIPT · Simulated payment · No real money was transferred";
    const footer = isInvoice
        ? "This is a computer-generated invoice from a fictional demo portal. It is not an official government invoice."
        : "This is a computer-generated receipt from a fictional demo portal. It is not an official government receipt.";
    const table = rows.map(function (r, i) {
        return '<tr style="animation:admDocRise .5s ease ' + (80 + i * 60) + 'ms both"><th>' + escapeHtml(r[0]) + "</th><td>" + escapeHtml(r[1] || "-") + "</td></tr>";
    }).join("");
    return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        + "<title>" + escapeHtml(title) + " " + escapeHtml(isInvoice ? doc.invoiceNo : doc.receiptNo) + "</title><style>" + ADM_DOC_CSS + "</style></head>"
        + '<body class="adm-doc-page"><div class="adm-doc"><div class="adm-doc-demo">' + escapeHtml(demo) + "</div>"
        + '<div class="adm-doc-head"><div class="adm-doc-brand">' + escapeHtml(doc.office) + '</div><div class="adm-doc-title">' + escapeHtml(title) + "</div></div>"
        + '<div class="adm-doc-hero"><div><span class="adm-doc-label">Total paid</span><strong class="adm-doc-amount">' + escapeHtml(admMoney(doc.amount)) + "</strong></div>"
        + '<span class="adm-doc-stamp">' + escapeHtml(doc.status) + "</span></div>"
        + '<table class="adm-doc-table">' + table + "</table>"
        + '<div class="adm-doc-foot">' + escapeHtml(footer) + "</div></div></body></html>";
}

async function admPayDownload(txn) {
    try {
        const doc = await adminRequest("/api/admin/payments/" + encodeURIComponent(txn) + "/document");
        const name = (doc.kind === "invoice" ? "invoice-" + doc.invoiceNo : "money-receipt-" + doc.receiptNo) + ".html";
        const url = URL.createObjectURL(new Blob([admDocHtml(doc)], { type: "text/html;charset=utf-8" }));
        const link = document.createElement("a");
        link.href = url;
        link.download = name;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    } catch (error) {
        admToast(error.message, false);
    }
}

function admPayKv(label, value) {
    return '<div class="adm-pay-kv"><span>' + escapeHtml(label) + "</span><strong>" + escapeHtml(value || "-") + "</strong></div>";
}

/* Review block: the officer verifies the payment or flags it with a note. */
function admPayReviewHtml(p) {
    const state = p.reviewStatus || "Unreviewed";
    const who = p.reviewedBy
        ? '<span class="adm-note">by ' + escapeHtml(p.reviewedBy) + " on " + escapeHtml(admDate(p.reviewedAt)) + "</span>" : "";
    return '<div class="adm-review">' +
        '<div class="adm-review-state">' + admPill(state, ADM_REVIEW_CLASS[state] || "muted") + who + "</div>" +
        (p.reviewNote ? '<p class="adm-review-note">' + escapeHtml(p.reviewNote) + "</p>" : "") +
        '<textarea class="adm-input" id="pay-review-note" rows="2" maxlength="300" placeholder="Officer note (required when flagging)"></textarea>' +
        '<div class="adm-pay-actions">' +
        '<button class="adm-btn small primary" type="button" data-review="Verified" data-txn="' + escapeHtml(p.id) + '">Mark verified</button>' +
        '<button class="adm-btn small danger" type="button" data-review="Flagged" data-txn="' + escapeHtml(p.id) + '">Flag for review</button>' +
        "</div></div>";
}

function admPayHtml(d) {
    const p = d.payment;
    const payer = d.payer;
    const app = d.application;
    const payRows = d.payments.map(function (x) {
        return '<tr data-pay="' + escapeHtml(x.id) + '"><td><strong>' + escapeHtml(x.id) + "</strong></td><td>" + escapeHtml(x.type)
            + '</td><td class="num">' + escapeHtml(admMoney(x.amount)) + "</td><td>" + escapeHtml(x.method) + "</td><td>"
            + statusBadge(x.status) + "</td><td>" + escapeHtml(admDate(x.date)) + "</td></tr>";
    }).join("");
    const appRows = d.applications.map(function (a) {
        return '<tr data-open="' + escapeHtml(a.id) + '"><td><strong>' + escapeHtml(a.id) + "</strong></td><td>" + escapeHtml(a.service)
            + "</td><td>" + statusBadge(a.status) + "</td><td>" + escapeHtml(admDate(a.date)) + "</td><td>"
            + (a.paid ? admPill("Paid", "ok") : admPill("Not paid", "muted")) + "</td></tr>";
    }).join("");
    const linked = app
        ? '<div class="adm-pay-grid">' + admPayKv("Application ID", app.id) + admPayKv("Service", app.service)
          + admPayKv("Status", app.status) + admPayKv("Submitted", admDate(app.date)) + "</div>"
          + '<div class="adm-pay-actions"><button class="adm-btn small" data-open="' + escapeHtml(app.id) + '">Open application</button></div>'
        : '<p class="adm-pay-note">This is a bill payment. No application is linked to it.</p>';
    return '<div class="adm-pay-head"><div><h2 id="app-modal-title">' + escapeHtml(p.id) + "</h2>"
        + '<div style="margin-top:6px">' + statusBadge(p.status) + " " + escapeHtml(p.type) + "</div></div>"
        + '<div class="adm-pay-amount">' + escapeHtml(admMoney(p.amount)) + "</div></div>"
        + '<div class="adm-pay-actions"><button class="adm-btn primary" data-pay-doc="' + escapeHtml(p.id) + '">'
        + (app ? "Download invoice" : "Download receipt") + "</button></div>"
        + '<div class="adm-pay-title">Payment</div><div class="adm-pay-grid">'
        + admPayKv("Reference", p.reference) + admPayKv("Method", p.method) + admPayKv("Date", admDate(p.date))
        + admPayKv("Total payments by this payer", d.paymentCount + " · " + admMoney(d.paidTotal)) + "</div>"
        + '<div class="adm-pay-title">Payer</div><div class="adm-pay-grid">'
        + admPayKv("Full name", payer.name) + admPayKv("NID (masked)", payer.nid) + admPayKv("Phone (masked)", payer.phone)
        + admPayKv("Email", payer.email) + admPayKv("Address", payer.address) + admPayKv("Registered", admDate(payer.registered))
        + admPayKv("Account", payer.active ? "Active" : "Disabled") + admPayKv("Approval", payer.approval) + "</div>"
        + '<div class="adm-pay-title">Review</div>' + admPayReviewHtml(p)
        + '<div class="adm-pay-title">Linked application</div>' + linked
        + '<div class="adm-pay-title">Applications by this payer</div>'
        + (appRows ? '<div class="adm-table-wrap"><table class="adm-table"><thead><tr><th>Application</th><th>Service</th><th>Status</th><th>Submitted</th><th>Fee</th></tr></thead><tbody>'
            + appRows + "</tbody></table></div>" : '<p class="adm-pay-note">No applications from this payer.</p>')
        + '<div class="adm-pay-title">Payment history of this payer</div>'
        + (payRows ? '<div class="adm-table-wrap"><table class="adm-table"><thead><tr><th>Transaction</th><th>Type</th><th>Amount</th><th>Method</th><th>Status</th><th>Date</th></tr></thead><tbody>'
            + payRows + "</tbody></table></div>" : '<p class="adm-pay-note">No payments.</p>');
}

async function admPayOpen(txn) {
    try {
        const d = await adminRequest("/api/admin/payments/" + encodeURIComponent(txn));
        admOpenId = null;
        admEl("app-modal-body").innerHTML = admPayHtml(d);
        admEl("app-modal-body").scrollTop = 0;
        admEl("app-modal").hidden = false;
    } catch (error) {
        admToast(error.message, false);
    }
}

async function admReviewPayment(txn, decision) {
    const field = admEl("pay-review-note");
    const note = field ? field.value.trim() : "";
    if (decision === "Flagged" && !note) {
        admToast("Write why this payment is flagged, then press the button again.", false);
        if (field) field.focus();
        return;
    }
    try {
        await adminRequest("/api/admin/payments/" + encodeURIComponent(txn) + "/review", {
            method: "POST",
            body: { decision: decision, note: note }
        });
        admToast(txn + (decision === "Verified" ? " marked verified" : " flagged for review"), true);
        await admLoad();
        admPayOpen(txn);
    } catch (error) {
        admToast(error.message, false);
    }
}

document.addEventListener("DOMContentLoaded", function () {
    const payBody = admEl("pay-body");
    if (payBody) payBody.addEventListener("click", function (event) {
        const row = event.target.closest("[data-pay]");
        if (row) admPayOpen(row.dataset.pay);
    });
    const modalBody = admEl("app-modal-body");
    if (modalBody) modalBody.addEventListener("click", function (event) {
        const payRow = event.target.closest("[data-pay]");
        if (payRow) { admPayOpen(payRow.dataset.pay); return; }
        const review = event.target.closest("[data-review]");
        if (review) { admReviewPayment(review.dataset.txn, review.dataset.review); return; }
        const doc = event.target.closest("[data-pay-doc]");
        if (doc) admPayDownload(doc.dataset.payDoc);
    });
});
