/* GovShield – My balance: a demo wallet. Money is added with a simulated top-up (no real money moves)
   and can be used to pay application fees and bills. */

function walletRender(w) {
    document.getElementById("walletBalance").textContent = formatMoney(w.balance);
    document.getElementById("walletLimitNote").textContent =
        "You can add from " + formatMoney(w.minLoad) + " to " + formatMoney(w.maxLoad) +
        " at a time. The balance cannot be more than " + formatMoney(w.maxBalance) + ".";
    const body = document.getElementById("walletHistory");
    body.innerHTML = w.ledger.length ? w.ledger.map(function (e) {
        const color = Number(e.amount) < 0 ? "#b91c1c" : "#065f46";
        return "<tr><td>" + escapeHtml(e.date) + "</td><td>" + escapeHtml(e.type) + "</td><td style=\"color:" + color + "\">" +
            escapeHtml(formatMoney(e.amount)) + "</td><td>" + escapeHtml(formatMoney(e.balance)) + "</td><td>" +
            escapeHtml(e.reference) + "</td></tr>";
    }).join("") : emptyRow(5, "No balance changes yet.");
}

async function walletLoad() {
    const body = document.getElementById("walletHistory");
    try {
        walletRender(await api.getWallet());
    } catch (error) {
        body.innerHTML = emptyRow(5, error.message);
    }
}

/* Shows "Your balance: BDT ..." next to the payment choices on the apply and pay pages. */
async function walletShowBalance(elementId) {
    const el = document.getElementById(elementId);
    if (!el) return;
    try {
        const w = await api.getWallet();
        el.textContent = "Your balance: " + formatMoney(w.balance);
    } catch (error) {
        el.textContent = "";
    }
}

async function walletTopUp() {
    const amountField = document.getElementById("walletAmount");
    const amount = amountField.value.trim();
    const methodInput = document.querySelector('input[name="walletMethod"]:checked');
    const method = methodInput ? methodInput.value : "";

    if (!/^\d+(\.\d{1,2})?$/.test(amount)) return showFormMessage("walletTopupBtn", "Enter an amount in BDT, for example 500.", false);
    if (Number(amount) < 10 || Number(amount) > 50000) return showFormMessage("walletTopupBtn", "Enter an amount from 10 to 50,000.", false);
    if (!method) return showFormMessage("walletTopupBtn", "Choose how you want to add money.", false);
    const trx = document.getElementById("walletTrx").value.trim();
    if (PAYMENT_REF_METHODS.indexOf(method) !== -1 && !/^[A-Za-z0-9]{10}$/.test(trx)) {
        return showFormMessage("walletTopupBtn", "Get a payment reference first, then type its 10 characters in the box.", false);
    }

    const button = document.getElementById("walletTopupBtn");
    button.disabled = true;
    button.textContent = "Adding...";
    try {
        const w = await api.topUpWallet({ amount: amount, method: method, trx: trx });
        amountField.value = "";
        document.getElementById("walletTrx").value = "";
        walletRender(w);
        showFormMessage("walletTopupBtn", "Money added (demo). Your new balance is " + formatMoney(w.balance) + ".", true);
    } catch (error) {
        const details = Object.values(error.fieldErrors || {}).join(" ");
        showFormMessage("walletTopupBtn", details || error.message, false);
    } finally {
        button.disabled = false;
        button.textContent = "Add money (demo)";
    }
}

onPageShow("wallet", function () {
    showFormMessage("walletTopupBtn", "", true);
    walletLoad();
});
