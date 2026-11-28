"use strict";
/* Open the print dialog when the speaker app links here with #print. */
if (window.location.hash === "#print") {
  window.addEventListener("load", function () { window.print(); });
}
