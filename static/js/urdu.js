// Only on Urdu pages. Translates the texts that the other scripts add, such as alerts.
// URDU (the words and patterns) is written into the page by base.html. The page itself
// was already translated by urdu.py, which works in the same way.
const urduPatterns = URDU.patterns.map(([pattern, urdu]) => [new RegExp(`^(?:${pattern})$`), urdu]);

// Keeps "O-", "#12" and phone numbers in their own order in a line from right to left
const keepOrder = text => text.includes("\u2066") ? text : text.replace(
  /(^|[^\w+-])((?:AB|A|B|O)[+-](?![\w+-])|#\d+|\d{1,2} [A-Z][a-z]{2} \d{4}(?:, \d\d:\d\d)?|\+?\d[\d -]{6,}\d)/g, "$1\u2066$2\u2069");

function inUrdu(text) {
  const plain = text.trim().replace(/\s+/g, " ");
  if (!plain) return text;
  if (Object.hasOwn(URDU.words, plain)) return keepOrder(URDU.words[plain]);
  for (const [pattern, urdu] of urduPatterns) {
    const found = plain.match(pattern);
    if (found) return keepOrder(urdu.replace(/\{(\d)\}/g, (_, n) => inUrdu(found[+n + 1] ?? "")));
  }
  return keepOrder(text);
}

function translateNode(node) {
  if (node.nodeType === Node.TEXT_NODE) {
    if (node.parentElement?.closest("script,style")) return;
    const urdu = inUrdu(node.data);
    if (urdu !== node.data) node.data = urdu;
  } else {
    node.childNodes.forEach(translateNode);
  }
}

new MutationObserver(changes => {
  for (const change of changes) {
    if (change.type === "characterData") translateNode(change.target);
    change.addedNodes.forEach(translateNode);
  }
}).observe(document.body, {childList: true, subtree: true, characterData: true});
