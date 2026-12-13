
document.addEventListener("DOMContentLoaded", function () {

    // Medicine search
    const searchInput = document.getElementById("drugSearch");

    if (searchInput) {

        searchInput.addEventListener("input", function () {

            const searchValue = this.value.toLowerCase();

            const rows = document.querySelectorAll(".searchable-row");

            rows.forEach(function (row) {

                const text = row.textContent.toLowerCase();

                row.style.display = text.includes(searchValue)
                    ? ""
                    : "none";

            });

        });

    }


    // Automatically dismiss notifications
    const alerts = document.querySelectorAll(".alert");

    alerts.forEach(function (alert) {

        setTimeout(function () {

            alert.style.transition = "opacity 0.5s";
            alert.style.opacity = "0";

            setTimeout(function () {
                alert.remove();
            }, 500);

        }, 4000);

    });

});
