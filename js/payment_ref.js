/* GovShield – payment codes for bKash, Nagad, Card and My balance top-up (demo).
   bKash and Nagad: the portal issues a 10-character reference for one exact amount; you type it back (6 to 20
   letters or numbers are accepted in the box). Card: the portal issues a 6-digit card code instead.
   Each code works once, for the citizen who asked for it, within 15 minutes. The server refuses any other text. */

const PAYMENT_REF_METHODS = ["bKash", "Nagad", "Card"];

/* One entry per page that takes these methods: the payment-method radio group, the reference box, its title,
   its note, the reference input, and how to read the amount. */
const PAYMENT_REF_PAGES = {
    pay: {
        radio: "payMethod", box: "payRefBox", title: "payRefTitle", note: "payRefNote", input: "payTrx",
        amount: function () { return document.getElementById("payAmount").value.trim(); }
    },
    apply: {
        radio: "applyPayMethod", box: "applyRefBox", title: "applyRefTitle", note: "applyRefNote", input: "applyTrx",
        amount: function () { return applyFees[document.getElementById("appService").value]; }
    },
    wallet: {
        radio: "walletMethod", box: "walletRefBox", title: "walletRefTitle", note: "walletRefNote", input: "walletTrx",
        amount: function () { return document.getElementById("walletAmount").value.trim(); }
    }
};

/* The client's first check, with the same rule the server uses. Returns an error message, or "" when the
   code is well formed. The server still checks that the code was issued to this citizen for this amount. */
function paymentRefFormatError(method, code) {
    if (PAYMENT_REF_METHODS.indexOf(method) === -1) return "";
    if (method === "Card") {
        return /^[0-9]{6}$/.test(code) ? "" : "Enter the 6-digit card code you were given. Get a card code first.";
    }
    return /^[A-Za-z0-9]{6,20}$/.test(code) ? "" : "Enter the 6 to 20 letter or number reference you were given. Get a reference first.";
}

function paymentRefCheckedMethod(page) {
    const checked = document.querySelector('input[name="' + PAYMENT_REF_PAGES[page].radio + '"]:checked');
    return checked ? checked.value : "";
}

/* Shows the reference box only when the chosen method needs one, and sets its title, length and hint for
   that method. The box is cleared when the method changes, so an old code is not sent for a new method. */
function paymentRefShowFor(page) {
    const config = PAYMENT_REF_PAGES[page];
    const box = document.getElementById(config.box);
    if (!box) return;
    const method = paymentRefCheckedMethod(page);
    const needed = PAYMENT_REF_METHODS.indexOf(method) !== -1;
    box.style.display = needed ? "" : "none";
    if (config.lastMethod !== undefined && config.lastMethod !== method) {
        const input = document.getElementById(config.input);
        if (input) input.value = "";
    }
    config.lastMethod = method;
    const title = document.getElementById(config.title);
    const input = document.getElementById(config.input);
    const isCard = method === "Card";
    if (title) title.textContent = isCard ? "Card code (6 digits)" : "bKash or Nagad reference (6 to 20 letters or numbers)";
    if (input) {
        input.maxLength = isCard ? 6 : 20;
        input.placeholder = isCard ? "6 digits" : "6 to 20 letters or numbers";
    }
}

/* Asks the server for a code for the chosen method and the current amount, and shows it under the box. */
async function paymentRefGet(page) {
    const config = PAYMENT_REF_PAGES[page];
    const note = document.getElementById(config.note);
    const method = paymentRefCheckedMethod(page);
    const amount = config.amount();
    if (!/^\d+(\.\d{1,2})?$/.test(String(amount === undefined ? "" : amount))) {
        note.textContent = "Enter the amount first (on the apply page, choose a service), then get the code.";
        return;
    }
    try {
        const ref = await api.issuePaymentRef({ method: method, amount: String(amount) });
        const label = method === "Card" ? "Card code" : method + " reference";
        note.textContent = label + ": " + ref.reference + "  (BDT " + ref.amount +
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
