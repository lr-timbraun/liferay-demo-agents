"""Visual and UX checks of a rendered page (#35): defects a viewer sees at a glance but a text check misses.

    findings = ux_checks.run(session)        # [{"check", "selector", "message"}], empty when the page is clean

Checks (ids for a step's "allow" list):
  h1          exactly one visible H1 in the page's main content (the theme header's site name is not counted)
  headings    no heading text (H1 to H3) twice on the page
  contrast    text contrast meets WCAG AA: 4.5:1, or 3:1 for large text (24px, or 18.66px bold)
  heights     cards side by side in a row have the same height
  gaps        cards in a row or grid have a visible gap between them, across and down
  alignment   a block is aligned like its siblings (not left-aligned among centred ones, or the other way round)

Only the page's own content is checked (#wrapper of Liferay's themes; Liferay's control and product menus are not).
Cards are boxes with a 'card' class, or a border, shadow or own background, at least 80 x 40 px. Text on an image or
gradient is not checked for contrast, since its background colour is unknown, and neither is disabled controls'
text, which WCAG exempts.
"""

CHECKS = ("h1", "headings", "contrast", "heights", "gaps", "alignment")
MARK = "data-lda-finding"

CHECK_JS = r"""(skip) => {
  const root = document.querySelector('#wrapper') || document.body;
  const findings = [];
  const seen = new Set();
  const visible = el => {
    if (el.closest('.cadmin, .control-menu, .lfr-product-menu-panel, [hidden]')) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const s = getComputedStyle(el);
    return s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.05;
  };
  const selector = el => {
    const parts = [];
    for (let e = el; e && e !== document.body && parts.length < 4; e = e.parentElement) {
      if (e.id && !/^\d/.test(e.id)) { parts.unshift('#' + CSS.escape(e.id)); break; }
      let p = e.tagName.toLowerCase();
      const cls = [...e.classList].filter(c => !/^(col|d|m[trblxy]?|p[trblxy]?)-/.test(c)).slice(0, 2);
      if (cls.length) p += '.' + cls.map(c => CSS.escape(c)).join('.');
      const parent = e.parentElement;
      if (parent) {
        const same = [...parent.children].filter(c => c.tagName === e.tagName);
        if (same.length > 1) p += `:nth-of-type(${same.indexOf(e) + 1})`;
      }
      parts.unshift(p);
    }
    return parts.join(' > ');
  };
  const add = (check, el, message) => {
    if (skip.includes(check)) return;
    const sel = selector(el);
    const key = check + sel;
    if (seen.has(key) || findings.length >= 40) return;
    seen.add(key);
    el.setAttribute('data-lda-finding', check);
    findings.push({check, selector: sel, message});
  };
  const text = el => (el.innerText || '').replace(/\s+/g, ' ').trim();

  // h1 and headings
  // the theme's header shows the site name as an H1 on every page: count the page's own content only
  const h1s = [...(root.querySelector('#main-content') || root).querySelectorAll('h1')].filter(visible);
  if (h1s.length !== 1) {
    if (h1s.length === 0) { if (!skip.includes('h1')) findings.push({check: 'h1', selector: 'h1', message: 'the page has no visible H1'}); }
    else h1s.slice(1).forEach(h => add('h1', h, `${h1s.length} visible H1 headings ("${h1s.map(text).join('", "').slice(0, 160)}"); a page has one`));
  }
  const byText = {};
  [...root.querySelectorAll('h1, h2, h3')].filter(visible).forEach(h => {
    const t = text(h).toLowerCase();
    if (t) (byText[t] = byText[t] || []).push(h);
  });
  Object.entries(byText).forEach(([t, list]) => {
    if (list.length > 1) list.slice(1).forEach(h => add('headings', h, `the heading "${text(h)}" appears ${list.length} times`));
  });

  // contrast
  const parse = c => {
    const m = c && c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const v = m[1].split(/[ ,\/]+/).filter(Boolean).map(parseFloat);
    return {r: v[0], g: v[1], b: v[2], a: v.length > 3 ? v[3] : 1};
  };
  const lum = c => {
    const ch = x => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); };
    return 0.2126 * ch(c.r) + 0.7152 * ch(c.g) + 0.0722 * ch(c.b);
  };
  const blend = (top, bottom) => ({
    r: top.r * top.a + bottom.r * (1 - top.a), g: top.g * top.a + bottom.g * (1 - top.a),
    b: top.b * top.a + bottom.b * (1 - top.a), a: 1,
  });
  const background = el => {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.backgroundImage && s.backgroundImage !== 'none') return null;
      const c = parse(s.backgroundColor);
      if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; }
    }
    let result = {r: 255, g: 255, b: 255, a: 1};
    for (let i = layers.length - 1; i >= 0; i--) result = blend(layers[i], result);
    return result;
  };
  const owners = new Set();
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode: n => n.nodeValue.trim().length > 1 ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT,
  });
  for (let n = walker.nextNode(), count = 0; n && count < 4000; n = walker.nextNode(), count++) {
    const el = n.parentElement;
    if (!el || owners.has(el) || !visible(el) || el.closest('svg, script, style, noscript')) continue;
    // WCAG exempts disabled controls
    if (el.closest(':disabled, [aria-disabled=true], .disabled')) continue;
    owners.add(el);
    const s = getComputedStyle(el);
    const fg = parse(s.color);
    const bg = background(el);
    if (!fg || !bg) continue;
    const color = fg.a < 1 ? blend(fg, bg) : fg;
    const l1 = lum(color), l2 = lum(bg);
    const ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
    const size = parseFloat(s.fontSize), bold = parseInt(s.fontWeight, 10) >= 700;
    const large = size >= 24 || (bold && size >= 18.66);
    const need = large ? 3 : 4.5;
    if (ratio < need) {
      add('contrast', el, `text "${n.nodeValue.trim().slice(0, 40)}" has contrast ${ratio.toFixed(2)}:1, needs ${need}:1 (${s.color} on rgb(${Math.round(bg.r)}, ${Math.round(bg.g)}, ${Math.round(bg.b)}))`);
    }
  }

  // cards: heights, gaps, by signature and row
  const cardLike = el => {
    if (!visible(el)) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 80 || r.height < 40) return false;
    if ([...el.classList].some(c => /(^|-)card($|-)/.test(c) && !/card-(body|header|footer|title|text|img|subtitle|link)/.test(c))) return true;
    const s = getComputedStyle(el);
    const border = ['Top', 'Right', 'Bottom', 'Left'].filter(side => parseFloat(s['border' + side + 'Width']) > 0 && s['border' + side + 'Style'] !== 'none').length >= 3;
    const shadow = s.boxShadow && s.boxShadow !== 'none';
    const bgc = parse(s.backgroundColor);
    const parentBg = el.parentElement ? background(el.parentElement) : null;
    const ownBg = bgc && bgc.a > 0.5 && parentBg && Math.abs(lum(bgc) - lum(parentBg)) > 0.02;
    return border || shadow || ownBg;
  };
  const cards = [...root.querySelectorAll('div, li, article, section, a')].filter(cardLike);
  const groups = {};
  cards.forEach(el => {
    const sig = el.tagName + '.' + [...el.classList].filter(c => !/^(active|show|hover|focus)$/.test(c)).sort().join('.');
    (groups[sig] = groups[sig] || []).push(el);
  });
  Object.values(groups).forEach(list => {
    if (list.length < 2) return;
    // nested cards of the same kind count once: keep the outermost
    list = list.filter(el => !list.some(o => o !== el && o.contains(el)));
    const boxes = list.map(el => ({el, r: el.getBoundingClientRect()}));
    const rows = [];
    boxes.sort((a, b) => a.r.top - b.r.top || a.r.left - b.r.left).forEach(b => {
      const row = rows.find(rw => Math.abs(rw[0].r.top - b.r.top) <= 3);
      row ? row.push(b) : rows.push([b]);
    });
    rows.forEach(row => {
      if (row.length < 2) return;
      row.sort((a, b) => a.r.left - b.r.left);
      const heights = row.map(b => b.r.height);
      const low = Math.min(...heights), high = Math.max(...heights);
      if (high - low > 4) {
        const odd = row.find(b => b.r.height === low);
        add('heights', odd.el, `cards in one row have different heights (${heights.map(h => Math.round(h)).join(', ')} px)`);
      }
      for (let i = 1; i < row.length; i++) {
        const gap = row[i].r.left - row[i - 1].r.right;
        if (gap < 1) add('gaps', row[i].el, `no gap between cards side by side (${Math.round(gap)} px)`);
      }
    });
    for (let i = 1; i < rows.length; i++) {
      rows[i].forEach(b => {
        const above = rows[i - 1].filter(a => a.r.left < b.r.right && b.r.left < a.r.right);
        above.forEach(a => {
          const gap = b.r.top - a.r.bottom;
          if (gap < 1) add('gaps', b.el, `no gap between rows of cards (${Math.round(gap)} px)`);
        });
      });
    }
  });

  // alignment of stacked siblings
  // Where a block's content sits: inside the block when the content is narrower than the block, else where the
  // block sits inside its parent. 'centre', 'left', 'right', or null when it cannot be told (content fills the box).
  const inner = el => {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return {
      left: r.left + parseFloat(s.paddingLeft) + parseFloat(s.borderLeftWidth),
      right: r.right - parseFloat(s.paddingRight) - parseFloat(s.borderRightWidth),
    };
  };
  const side = (c, box) => {
    if (Math.abs((c.left + c.right) / 2 - (box.left + box.right) / 2) <= 4) return 'centre';
    if (Math.abs(c.left - box.left) <= 4) return 'left';
    if (Math.abs(c.right - box.right) <= 4) return 'right';
    return null;
  };
  const placement = (el, parent) => {
    // the extent of the text itself: block children span their whole box, so a range over them says nothing
    const c = {left: Infinity, right: -Infinity, width: 0};
    const texts = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = texts.nextNode(); t; t = texts.nextNode()) {
      if (!t.nodeValue.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(t);
      const r = range.getBoundingClientRect();
      if (r.width < 1) continue;
      c.left = Math.min(c.left, r.left);
      c.right = Math.max(c.right, r.right);
    }
    c.width = c.right - c.left;
    if (!(c.width >= 1)) return null;
    const own = inner(el);
    if (c.width < (own.right - own.left) * 0.8) return side(c, own);
    const box = el.getBoundingClientRect(), outer = inner(parent);
    if (box.width > (outer.right - outer.left) * 0.8) return null;
    return side(box, outer);
  };
  [...root.querySelectorAll('*')].forEach(parent => {
    if (!visible(parent) || getComputedStyle(parent).display.includes('flex') && getComputedStyle(parent).flexDirection.startsWith('row')) return;
    const kids = [...parent.children].filter(k => visible(k) && !/^(SCRIPT|STYLE|BR|HR)$/.test(k.tagName) && text(k));
    if (kids.length < 3) return;
    const places = kids.map(k => placement(k, parent));
    const centred = places.filter(p => p === 'centre').length;
    const left = places.filter(p => p === 'left').length;
    if (centred >= 2 && left >= 1 && centred > left) {
      kids.forEach((k, i) => places[i] === 'left' && add('alignment', k, 'left-aligned while the blocks around it are centred'));
    } else if (left >= 2 && centred >= 1 && left > centred) {
      kids.forEach((k, i) => places[i] === 'centre' && add('alignment', k, 'centred while the blocks around it are left-aligned'));
    }
  });
  return findings;
}"""

CLEAR_JS = "() => document.querySelectorAll('[data-lda-finding]').forEach(e => e.removeAttribute('data-lda-finding'))"
HIGHLIGHT_CSS = "[data-lda-finding] { outline: 3px solid #e0007a !important; outline-offset: 2px !important; }"


def run(session, allow=()):
    """The findings on the current page, as {"check", "selector", "message"}; checks named in allow are skipped.
    Marks the elements found so that highlight() can outline them in a screenshot."""
    unknown = [a for a in allow if a not in CHECKS]
    if unknown:
        raise ValueError(f"unknown check(s) {', '.join(unknown)}; checks are {', '.join(CHECKS)}")
    session.page.evaluate(CLEAR_JS)
    return session.page.evaluate(CHECK_JS, list(allow))


def highlight(session, path, full_page=True):
    """A screenshot with every element of the last run() outlined in magenta."""
    handle = session.page.add_style_tag(content=HIGHLIGHT_CSS)
    try:
        return session.screenshot(path, full_page=full_page)
    finally:
        handle.evaluate("e => e.remove()")
