"use strict";
/* Print button on screen; open the print dialog straight away when linked with #print. */
(function () {
  const button = document.getElementById("print-now");
  if (button) button.addEventListener("click", function () { window.print(); });
  if (window.location.hash === "#print") {
    window.addEventListener("load", function () { window.print(); });
  }
})();
