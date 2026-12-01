/**
 * Agent deep links for the Cursorz control panel: `#agent=<id>` highlights
 * an agent card and scrolls it into view; clicking a card keeps the URL
 * shareable. Card clicks on action buttons are ignored.
 * Browser: <script src="agent_share.js"></script> exposes window.AgentShare.
 * Node: require('./agent_share.js') returns the same API (unit-tested).
 * Agent ids are opaque tokens ([A-Za-z0-9_.:-]{1,128}); anything else
 * resolves to null and the panel behaves as if no fragment was given.
 */
(function (root, factory) {
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = factory();
  } else {
    root.AgentShare = factory();
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  var ID_RE = /^[A-Za-z0-9_.:-]{1,128}$/;

  function cleanId(value) {
    if (typeof value !== 'string') return null;
    var t = value.trim();
    return ID_RE.test(t) ? t : null;
  }

  function parseAgentHash(hash) {
    if (typeof hash !== 'string') return null;
    var h = hash.trim();
    if (h.charAt(0) === '#') h = h.slice(1);
    var m = /^(?:agent=)?(.+)$/.exec(h);
    if (!m) return null;
    try {
      return cleanId(decodeURIComponent(m[1].replace(/\+/g, ' ')));
    } catch (e) {
      return null;
    }
  }

  function buildAgentHash(agentId) {
    var clean = cleanId(agentId);
    if (!clean) return '';
    return '#agent=' + encodeURIComponent(clean);
  }

  return {
    parseAgentHash: parseAgentHash,
    buildAgentHash: buildAgentHash,
    cleanId: cleanId
  };
});
