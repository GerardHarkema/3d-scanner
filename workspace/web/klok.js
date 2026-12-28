// Wekker voor app.js. In een worker, want in een tabblad op de achtergrond laat de browser
// gewone timers na een tijdje nog maar één keer per minuut lopen.
onmessage = e => setTimeout(() => postMessage(0), e.data);
