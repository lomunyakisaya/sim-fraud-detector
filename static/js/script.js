document.addEventListener("DOMContentLoaded", function () {
    const alertForms = document.querySelectorAll(".resolution-form");
    alertForms.forEach(function (form) {
        form.addEventListener("submit", function (event) {
            const decision = form.querySelector('textarea[name="decision"]');
            if (decision && !decision.value.trim()) {
                event.preventDefault();
                decision.focus();
            }
        });
    });
});
