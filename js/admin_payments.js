/* GovShield – Admin: payment details in one window (additive).
   Opens from a row in the Payments tab and shows the payment, the payer's record, the payer's
   other payments and applications, the linked application, and the invoice or receipt to download.
   Uses only /api/admin/payments/* and the existing admin session. Loaded after admin.js. */

function admPayRow(label, value) {
    return "<tr><th>" + escapeHtml(label) + "</th><td>" + escapeHtml(value || "-") + "</td></tr>";
}

/* Downloads the invoice or receipt of a payment as a PDF file made by the server (administrator session). */
async function admPayDownload(txn) {
    const token = sessionStorage.getItem(ADM_TOKEN_KEY);
    try {
        const response = await fetch("/api/admin/payments/" + encodeURIComponent(txn) + "/document.pdf", {
            headers: token ? { "Authorization": "Bearer " + token } : {}
        });
        if (!response.ok) {
            let data = {};
            try { data = await response.json(); } catch (e) { /* not JSON */ }
            throw new Error(data.error || "The file could not be downloaded.");
        }
        const match = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") || "");
        const url = URL.createObjectURL(await response.blob());
        const link = document.createElement("a");
        link.href = url;
        link.download = match ? match[1] : "payment-" + txn + ".pdf";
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
