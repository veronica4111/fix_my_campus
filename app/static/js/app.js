// Vanilla JS: mobile nav, client-side validation, character counters, loading states.
// Validation here is a convenience only; the server re-validates every submission.
(function () {
  "use strict";

  // Mobile navigation toggle
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Character counters
  function bindCounter(inputId, counterId) {
    var input = document.getElementById(inputId);
    var counter = document.getElementById(counterId);
    if (!input || !counter) return;
    var update = function () { counter.textContent = input.value.length; };
    input.addEventListener("input", update);
    update();
  }
  bindCounter("description", "desc-count");
  bindCounter("admin_update", "note-count");

  // Submit report form validation
  var MAX_IMAGE_BYTES = 5 * 1024 * 1024;
  var IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

  var form = document.getElementById("report-form");
  if (form) {
    var rules = {
      title: function (v) { return v.trim().length >= 5 ? "" : "Enter a title of at least 5 characters."; },
      description: function (v) { return v.trim().length >= 10 ? "" : "Describe the problem in at least 10 characters."; },
      category: function (v) { return v ? "" : "Choose a category."; },
      building: function (v) { return v.trim() ? "" : "Enter the building."; },
      room: function (v) { return v.trim() ? "" : "Enter the room."; }
    };

    var setError = function (name, message) {
      var el = form.elements[name];
      var out = form.querySelector('[data-error-for="' + name + '"]');
      var field = el.closest(".field");
      if (out) out.textContent = message;
      if (field) field.classList.toggle("invalid", Boolean(message));
      el.setAttribute("aria-invalid", message ? "true" : "false");
    };

    var checkImage = function () {
      var file = form.elements.image.files[0];
      var message = "";
      if (file) {
        if (IMAGE_TYPES.indexOf(file.type) === -1) message = "Image must be a JPG, PNG or WebP file.";
        else if (file.size > MAX_IMAGE_BYTES) message = "Image must be 5 MB or smaller.";
      }
      setError("image", message);
      return !message;
    };

    Object.keys(rules).forEach(function (name) {
      form.elements[name].addEventListener("blur", function () {
        setError(name, rules[name](form.elements[name].value));
      });
    });
    form.elements.image.addEventListener("change", checkImage);

    form.addEventListener("submit", function (e) {
      var firstInvalid = null;
      Object.keys(rules).forEach(function (name) {
        var message = rules[name](form.elements[name].value);
        setError(name, message);
        if (message && !firstInvalid) firstInvalid = form.elements[name];
      });
      if (!checkImage() && !firstInvalid) firstInvalid = form.elements.image;

      if (firstInvalid) {
        e.preventDefault();
        firstInvalid.focus();
        return;
      }
      var btn = document.getElementById("submit-btn");
      btn.disabled = true;
      btn.textContent = "Submitting…";
    });
  }

  // Admin status form loading state
  var statusForm = document.getElementById("status-form");
  if (statusForm) {
    statusForm.addEventListener("submit", function () {
      var btn = document.getElementById("status-btn");
      btn.disabled = true;
      btn.textContent = "Saving…";
    });
  }
})();
