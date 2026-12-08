/* GovShield – payment reference for bKash, Nagad and Card (demo).
   The portal issues a 10-character reference for one exact amount. It works once, for the citizen who
   asked for it, within 15 minutes. The server refuses any other text, so a made-up reference is not accepted. */

const PAYMENT_REF_METHODS = ["bKash", "Nagad", "Card"];

/* One entry per page that takes bKash, Nagad or Card: the payment-method radio group, the reference box,
   its note, the reference input, and how to read the amount. */
const PAYMENT_REF_PAGES = {
    pay: {
        radio: "payMethod", box: "payRefBox", note: "payRefNote", input: "payTrx",
        amount: function () { return document.getElementById("payAmount").value.trim(); }
    },
    apply: {
        radio: "applyPayMethod", box: "applyRefBox", note: "applyRefNote", input: "applyTrx",
        amount: function () { return applyFees[document.getElementById("appService").value]; }
    },
    wallet: {
        radio: "walletMethod", box: "walletRefBox", note: "walletRefNote", input: "walletTrx",
        amount: function () { return document.getElementById("walletAmount").value.trim(); }
    }
};

function paymentRefCheckedMethod(page) {
    const checked = document.querySelector('input[name="' + PAYMENT_REF_PAGES[page].radio + '"]:checked');
    return checked ? checked.value : "";
}

/* Shows the reference box only when the chosen method needs one. */
function paymentRefShowFor(page) {
    const box = document.getElementById(PAYMENT_REF_PAGES[page].box);
    if (!box) return;
    const needed = PAYMENT_REF_METHODS.indexOf(paymentRefCheckedMethod(page)) !== -1;
    box.style.display = needed ? "" : "none";
}

/* Asks the server for a reference for the chosen method and the current amount, and shows it under the box. */
async function paymentRefGet(page) {
    const config = PAYMENT_REF_PAGES[page];
    const note = document.getElementById(config.note);
    const method = paymentRefCheckedMethod(page);
    const amount = config.amount();
    if (!/^\d+(\.\d{1,2})?$/.test(String(amount === undefined ? "" : amount))) {
        note.textContent = "Enter the amount first (on the apply page, choose a service), then get the reference.";
        return;
    }
    try {
        const ref = await api.issuePaymentRef({ method: method, amount: String(amount) });
        note.textContent = method + " reference: " + ref.reference + "  (BDT " + ref.amount +
            ", works once, valid " + ref.validMinutes + " minutes). Type it in the box above.";
    } catch (error) {
        note.textContent = error.message;
    }
}

document.addEventListener("DOMContentLoaded", function () {
    Object.keys(PAYMENT_REF_PAGES).forEach(function (page) {
        document.querySelectorAll('input[name="' + PAYMENT_REF_PAGES[page].radio + '"]').forEach(function (radio) {
            radio.addEventListener("change", function () { paymentRefShowFor(page); });
        });
        paymentRefShowFor(page);
    });
});
