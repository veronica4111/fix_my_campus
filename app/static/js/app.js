(function () {
  "use strict";

  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");

  if (toggle && nav) {
    var closeNav = function () {
      nav.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "Open navigation");
    };

    toggle.addEventListener("click", function () {
      var isOpen = toggle.getAttribute("aria-expanded") === "true";
      toggle.setAttribute("aria-expanded", String(!isOpen));
      toggle.setAttribute("aria-label", isOpen ? "Open navigation" : "Close navigation");
      nav.classList.toggle("is-open", !isOpen);
    });

    nav.addEventListener("click", function (event) {
      if (event.target.closest("a")) closeNav();
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && nav.classList.contains("is-open")) {
        closeNav();
        toggle.focus();
      }
    });

    document.addEventListener("click", function (event) {
      if (nav.classList.contains("is-open") && !nav.contains(event.target) && !toggle.contains(event.target)) {
        closeNav();
      }
    });
  }

  function bindSearch(inputId, listId) {
    var input = document.getElementById(inputId);
    var list = document.getElementById(listId);
    if (!input || !list) return;

    var items = Array.prototype.slice.call(list.querySelectorAll("[data-searchable]"));
    var empty = document.querySelector("[data-search-empty]");

    input.addEventListener("input", function () {
      var query = input.value.trim().toLocaleLowerCase();
      var visible = 0;
      items.forEach(function (item) {
        var matches = (item.getAttribute("data-search") || "").toLocaleLowerCase().includes(query);
        item.hidden = !matches;
        if (matches) visible += 1;
      });
      if (empty) empty.hidden = visible !== 0 || query.length === 0;
    });
  }

  bindSearch("report-search", "report-list");
  bindSearch("admin-search", "admin-report-list");

  function bindCounter(inputId, counterId) {
    var input = document.getElementById(inputId);
    var counter = document.getElementById(counterId);
    if (!input || !counter) return;

    var update = function () {
      counter.textContent = String(input.value.length);
    };
    input.addEventListener("input", update);
    update();
  }

  bindCounter("description", "desc-count");
  bindCounter("admin_update", "note-count");

  var passwordToggle = document.querySelector("[data-password-toggle]");
  if (passwordToggle) {
    var passwordInput = document.getElementById(passwordToggle.getAttribute("data-password-toggle"));
    if (passwordInput) {
      passwordToggle.addEventListener("click", function () {
        var showPassword = passwordInput.type === "password";
        passwordInput.type = showPassword ? "text" : "password";
        passwordToggle.textContent = showPassword ? "Hide" : "Show";
        passwordToggle.setAttribute("aria-pressed", String(showPassword));
      });
    }
  }

  var reportForm = document.getElementById("report-form");
  if (reportForm) {
    var maxImageBytes = 5 * 1024 * 1024;
    var imageTypes = ["image/jpeg", "image/png", "image/webp"];
    var rules = {
      title: function (value) { return value.trim().length >= 5 ? "" : "Enter a title of at least 5 characters."; },
      description: function (value) { return value.trim().length >= 10 ? "" : "Describe the problem in at least 10 characters."; },
      category: function (value) { return value ? "" : "Choose a category."; },
      building: function (value) { return value.trim() ? "" : "Enter the building."; },
      room: function (value) { return value.trim() ? "" : "Enter the room."; }
    };
    var imageInput = reportForm.elements.image;
    var uploadZone = document.getElementById("upload-zone");
    var uploadContent = document.getElementById("upload-content");
    var uploadPreview = document.getElementById("upload-preview");
    var imagePreview = document.getElementById("image-preview");
    var imageName = document.getElementById("image-name");
    var imageRemove = document.getElementById("image-remove");
    var previewUrl = null;

    var setError = function (name, message) {
      var field = reportForm.elements[name];
      var output = reportForm.querySelector('[data-error-for="' + name + '"]');
      var wrapper = field.closest(".field");
      if (output) output.textContent = message;
      if (wrapper) wrapper.classList.toggle("invalid", Boolean(message));
      field.setAttribute("aria-invalid", message ? "true" : "false");
    };

    var clearPreview = function () {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        previewUrl = null;
      }
      if (imagePreview) imagePreview.removeAttribute("src");
      if (uploadPreview) uploadPreview.hidden = true;
      if (uploadContent) uploadContent.hidden = false;
    };

    var displaySelectedImage = function (file) {
      if (!file) {
        clearPreview();
        return;
      }
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = URL.createObjectURL(file);
      imagePreview.src = previewUrl;
      imageName.textContent = file.name;
      uploadContent.hidden = true;
      uploadPreview.hidden = false;
    };

    var checkImage = function () {
      var file = imageInput.files && imageInput.files[0];
      var message = "";
      if (file) {
        if (imageTypes.indexOf(file.type) === -1) message = "Image must be a JPG, PNG or WebP file.";
        else if (file.size > maxImageBytes) message = "Image must be 5 MB or smaller.";
      }
      setError("image", message);
      return !message;
    };

    Object.keys(rules).forEach(function (name) {
      reportForm.elements[name].addEventListener("blur", function () {
        setError(name, rules[name](reportForm.elements[name].value));
      });
    });

    imageInput.addEventListener("change", function () {
      displaySelectedImage(imageInput.files[0]);
      checkImage();
    });

    if (uploadZone) {
      ["dragenter", "dragover"].forEach(function (eventName) {
        uploadZone.addEventListener(eventName, function (event) {
          event.preventDefault();
          uploadZone.classList.add("is-dragging");
        });
      });
      ["dragleave", "drop"].forEach(function (eventName) {
        uploadZone.addEventListener(eventName, function (event) {
          event.preventDefault();
          uploadZone.classList.remove("is-dragging");
        });
      });
      uploadZone.addEventListener("drop", function (event) {
        var files = event.dataTransfer && event.dataTransfer.files;
        if (!files || !files.length) return;
        imageInput.files = files;
        displaySelectedImage(files[0]);
        checkImage();
      });
    }

    if (imageRemove) {
      imageRemove.addEventListener("click", function () {
        imageInput.value = "";
        clearPreview();
        setError("image", "");
      });
    }

    reportForm.addEventListener("submit", function (event) {
      var firstInvalid = null;
      Object.keys(rules).forEach(function (name) {
        var input = reportForm.elements[name];
        var message = rules[name](input.value);
        setError(name, message);
        if (message && !firstInvalid) firstInvalid = input;
      });
      if (!checkImage() && !firstInvalid) firstInvalid = imageInput;

      if (firstInvalid) {
        event.preventDefault();
        firstInvalid.focus();
        return;
      }
      var submitButton = document.getElementById("submit-btn");
      if (submitButton) {
        submitButton.disabled = true;
        submitButton.innerHTML = "Sending report <span aria-hidden=\"true\">…</span>";
      }
    });
  }

  var statusForm = document.getElementById("status-form");
  if (statusForm) {
    statusForm.addEventListener("submit", function () {
      var button = document.getElementById("status-btn");
      if (button) {
        button.disabled = true;
        button.textContent = "Saving update…";
      }
    });
  }
})();
