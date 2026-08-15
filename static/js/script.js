// =====================================================
// PASSWORD TOGGLE
// =====================================================

function togglePassword(id, button) {

    const input = document.getElementById(id);

    if (!input) {
        return;
    }

    const icon = button ? button.querySelector("i") : null;
    const isHidden = input.type === "password";

    input.type = isHidden ? "text" : "password";

    if (icon) {
        icon.classList.toggle("bi-eye", !isHidden);
        icon.classList.toggle("bi-eye-slash", isHidden);
    }

    if (button) {
        button.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
    }
}


// =====================================================
// FILE INPUT
// =====================================================

document.addEventListener(
    "DOMContentLoaded",
    function () {

        const fileInput =
            document.getElementById("fileInput");

        const fileName =
            document.getElementById("fileName");

        const dropZone =
            document.getElementById("dropZone");


        if (fileInput) {

            fileInput.addEventListener(
                "change",
                function () {

                    if (this.files.length > 0) {

                        fileName.textContent =
                            "Selected: " +
                            this.files[0].name;

                    }

                }
            );

        }


        // =================================================
        // DRAG AND DROP
        // =================================================

        if (dropZone && fileInput) {

            dropZone.addEventListener(
                "dragover",
                function (event) {

                    event.preventDefault();

                    dropZone.classList.add(
                        "dragover"
                    );

                }
            );

            dropZone.addEventListener(
                "dragleave",
                function () {

                    dropZone.classList.remove(
                        "dragover"
                    );

                }
            );

            dropZone.addEventListener(
                "drop",
                function (event) {

                    event.preventDefault();

                    dropZone.classList.remove(
                        "dragover"
                    );

                    if (event.dataTransfer.files.length) {

                        fileInput.files =
                            event.dataTransfer.files;

                        fileName.textContent =
                            "Selected: " +
                            event.dataTransfer.files[0].name;

                    }

                }
            );

        }

    }
);


// =====================================================
// DELETE CONFIRMATION
// =====================================================

function confirmDelete() {

    return confirm(
        "Are you sure you want to delete this record?"
    );

}

// =====================================================
// AUTO-HIDE FLASH MESSAGES
// Messages such as login/register/upload success or
// duplicate-file notices disappear automatically.
// =====================================================
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll(".flash-container .alert").forEach(function (alert) {
        setTimeout(function () {
            if (window.bootstrap && bootstrap.Alert) {
                bootstrap.Alert.getOrCreateInstance(alert).close();
            } else {
                alert.remove();
            }
        }, 3000);
    });
});
