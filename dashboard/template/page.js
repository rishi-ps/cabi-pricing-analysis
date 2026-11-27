/* Page logic for the bikeshare pricing dashboard. All numbers come from DATA (built by src/05_build_dashboard.py). */
(() => {
  const { h, fmt } = K;
  const $ = (id) => document.getElementById(id);
  const dollars = (x) => "$" + x.toFixed(2);
  const sig = (e) => e.lo > 0 || e.hi < 0;
  const AREA_NAME = { "MD + VA": "Maryland + Virginia", MD: "Maryland", VA: "Virginia", DC: "DC", All: "the whole region" };

  K.initTheme($("theme"));

  /* ---------- KPIs ---------- */
  const T = DATA.total;
  const eff = (area, seg) => DATA.effects.find((e) => e.area === area && e.segment === seg);
  const mdvaMember = eff("MD + VA", "Member e-bike"), mdvaCE = eff("MD + VA", "Casual e-bike"), mdvaCC = eff("MD + VA", "Casual classic");
  const kpi = (cls, label, value, note) => h("div", { class: "kpi " + cls }, h("p", { class: "label", text: label }), h("p", { class: "value", text: value }), note ? h("p", { class: "note", text: note }) : null);
  $("h1-rides").textContent = Math.abs(Math.round(T.ride_change_pct)) + "%";
  $("h1-rev").textContent = Math.round(T.revenue_change_pct) + "%";
  $("kpis").append(
    kpi("hero-kpi", "More money from ride fees", fmt.spct(T.revenue_change_pct, 0), `${fmt.money(T.revenue)} in Aug 1–28, vs ${fmt.money(T.cf_revenue)} at the old prices`),
    kpi("", "Member e-bike rides (suburbs)", fmt.spct(mdvaMember.est, 0), "After a 50% price rise, first two weeks"),
    kpi("", "Casual rides, despite ~2× fares", "≈ 0%", `E-bike ${fmt.spct(mdvaCE.est, 1)}, classic ${fmt.spct(mdvaCC.est, 1)}: no clear change`),
  );

  /* ---------- 1. Prices ---------- */
  const PR = DATA.prices.slice().sort((a, b) => b.change - a.change);
  $("prices-legend").append(K.legend([{ name: "Old prices", color: "var(--ref)", kind: "rect" }, { name: "New prices (from Aug 1)", color: "var(--c1)", kind: "rect" }]));
  K.bars($("prices-chart"), {
    ariaLabel: "Average fee per ride, old vs new prices, by rider and bike type.",
    series: [{ name: "Old prices", color: "var(--ref)" }, { name: "New prices", color: "var(--c1)" }],
    cats: PR.map((p) => ({ label: `${p.segment}  ·  ${p.change > 0 ? "+" + p.change + "%" : "no change"}`, values: [p.old, p.new], tip: `Average ride: ${p.minutes} minutes` })),
    fmt: dollars,
  });
  $("prices-table").append(K.dataTable("Average fee per ride, Aug 1–28, 2025 rides", [
    { label: "Ride type", get: (p) => p.segment }, { label: "Old prices", num: true, get: (p) => dollars(p.old) },
    { label: "New prices", num: true, get: (p) => dollars(p.new) }, { label: "Change", num: true, get: (p) => fmt.spct(p.change, 0) },
    { label: "Average minutes", num: true, get: (p) => p.minutes.toFixed(1) }], PR));

  /* ---------- 2. Rider reaction: effect sizes and daily rides, one area control ---------- */
  const priceChange = Object.fromEntries(DATA.prices.map((p) => [p.segment, p.change]));
  const dates = DATA.daily.dates.map((d) => Date.parse(d + "T00:00:00Z"));
  const AUG1 = Date.parse("2025-08-01T00:00:00Z"), AUG7 = Date.parse("2025-08-07T00:00:00Z");
  const avg = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  let reactView = "effect", reactArea = "MD + VA";
  function drawEffect(el, legend, take, table) {
    const list = DATA.effects.filter((e) => e.area === reactArea);
    $("react-note").textContent = "Change in rides in the two weeks after prices rose, compared with members' classic rides. The line around each dot is the likely range.";
    legend.append(K.legend([{ name: "Fewer rides", color: "var(--down)", kind: "dot" }, { name: "More rides", color: "var(--up)", kind: "dot" }, { name: "No clear change", color: "var(--muted-mark)", kind: "dot" }]));
    K.forest(el, {
      ariaLabel: `Change in rides after the price rise in ${AREA_NAME[reactArea]}, by ride type, with 95% confidence intervals.`,
      rows: list.map((e) => ({ label: e.segment, sub: `price +${priceChange[e.segment]}%`, est: e.est, lo: e.lo, hi: e.hi, color: e.est < 0 ? "var(--down)" : "var(--up)", muted: !sig(e), tip: `${e.window}. ${sig(e) ? "Clear change (statistically significant)." : "No clear change (not statistically significant)."}` })),
      fmt: (x) => fmt.spct(x, 1), tickFmt: (x) => fmt.spct(x, 0), xDomain: [-70, 35],
    });
    const m = list.find((e) => e.segment === "Member e-bike");
    const casual = list.filter((e) => e.segment !== "Member e-bike");
    const casualText = casual.every((e) => !sig(e)) ? "casual rides showed no clear change" : "casual rides: " + casual.map((e) => `${e.segment.toLowerCase()} ${fmt.spct(e.est, 0)}${sig(e) ? "" : " (not clear)"}`).join(", ");
    take.append(h("strong", { text: `${AREA_NAME[reactArea]}: ` }), `member e-bike rides fell ${fmt.num(Math.abs(m.est), 0)}% after a 50% price rise, while ${casualText}.` + (reactArea === "DC" ? " DC is measured only through August 6, before the surge." : ""));
    table.append(K.dataTable(`Change in rides vs. member classic, ${AREA_NAME[reactArea]}`, [
      { label: "Ride type", get: (e) => e.segment }, { label: "Window", get: (e) => e.window }, { label: "Change", num: true, get: (e) => fmt.spct(e.est, 1) },
      { label: "95% interval", num: true, get: (e) => `${fmt.spct(e.lo, 1)} to ${fmt.spct(e.hi, 1)}` }, { label: "p-value", num: true, get: (e) => e.p < 0.001 ? "< 0.001" : e.p.toFixed(3) }], list));
  }
  function drawDaily(el, legend, take, table) {
    const eb = DATA.daily.series[`${reactArea}|Member e-bike`], cl = DATA.daily.series[`${reactArea}|Member classic`];
    $("react-note").textContent = "Members' rides per day, July 1 – September 3, 2025. If weather or the surge were the cause, both lines would fall together. Hover to read each day.";
    legend.append(K.legend([{ name: "E-bike (price +50%)", color: "var(--c1)" }, { name: "Classic (price unchanged)", color: "var(--ref)", kind: "dash" }]));
    K.lineChart(el, {
      ariaLabel: `Daily member rides in ${AREA_NAME[reactArea]}, July 1 to September 3, 2025, e-bike vs classic.`,
      height: 320, zero: true, xType: "time",
      series: [
        { name: "Member e-bike", color: "var(--c1)", pts: dates.map((d, i) => [d, eb[i]]) },
        { name: "Member classic", color: "var(--ref)", dash: true, pts: dates.map((d, i) => [d, cl[i]]) },
      ],
      markers: [{ x: AUG1, label: "New prices", anchor: "end" }, { x: AUG7, label: "DC surge begins" }],
      xFmt: fmt.dayLong, xTickFmt: fmt.day, yFmt: (y) => fmt.num(y), yTickFmt: fmt.compact,
      xTicks: (narrow) => ["2025-07-01", "2025-07-15", "2025-08-01", "2025-08-15", "2025-09-01"].filter((_, i) => !narrow || i % 2 === 0).map((d) => Date.parse(d + "T00:00:00Z")),
      tipNote: (x) => x >= AUG1 ? "New prices in effect" : "Old prices",
    });
    const i1 = dates.indexOf(AUG1), pre = (s) => s.slice(0, i1), post = (s) => s.slice(i1, i1 + 14);
    const ch = (s) => (avg(post(s)) / avg(pre(s)) - 1) * 100;
    take.append(h("strong", { text: `${AREA_NAME[reactArea]}: ` }), `from July to the first two weeks of August, member e-bike rides changed ${fmt.spct(ch(eb), 0)} while classic rides changed ${fmt.spct(ch(cl), 0)}.`);
    table.append(K.dataTable(`Average daily member rides, ${AREA_NAME[reactArea]}`, [
      { label: "Bike", get: (r) => r.name }, { label: "July 1–31", num: true, get: (r) => fmt.num(avg(pre(r.s))) },
      { label: "August 1–14", num: true, get: (r) => fmt.num(avg(post(r.s))) }, { label: "Change", num: true, get: (r) => fmt.spct(ch(r.s), 0) }],
      [{ name: "Member e-bike", s: eb }, { name: "Member classic", s: cl }]));
  }
  function drawReact() {
    const legend = $("react-legend"), take = $("react-takeaway"), table = $("react-table"), wrap = $("react-chart");
    [legend, take, table, wrap].forEach((e) => e.replaceChildren());
    const el = h("div", { class: "chart" }); wrap.append(el);
    (reactView === "effect" ? drawEffect : drawDaily)(el, legend, take, table);
  }
  $("react-controls").append(
    K.seg("View", [["effect", "Change in rides"], ["daily", "Day by day"]], reactView, (v) => { reactView = v; drawReact(); }),
    K.seg("Area", [["MD + VA", "Suburbs (MD + VA)"], ["MD", "Maryland"], ["VA", "Virginia"], ["DC", "DC"]], reactArea, (v) => { reactArea = v; drawReact(); }),
  );
  drawReact();

  /* ---------- 4. Revenue ---------- */
  const SEGS = ["Casual e-bike", "Casual classic", "Member e-bike", "Member classic"];
  let revArea = "All";
  $("revenue-legend").append(K.legend([{ name: "If prices hadn't changed (estimate)", color: "var(--ref)", kind: "rect" }, { name: "What the new prices earned", color: "var(--c1)", kind: "rect" }]));
  const revWrap = h("div"); $("revenue-chart").append(revWrap);
  function revRows(area) {
    return SEGS.map((seg) => {
      const rs = DATA.revenue.filter((x) => x.segment === seg && (area === "All" || x.area === area));
      const sum = (k) => rs.reduce((a, x) => a + x[k], 0);
      return { segment: seg, revenue: sum("revenue"), cf_revenue: sum("cf_revenue"), trips: sum("trips"), cf_trips: sum("cf_trips") };
    });
  }
  function drawRevenue() {
    const rs = revRows(revArea);
    revWrap.replaceChildren(); const el = h("div", { class: "chart" }); revWrap.append(el);
    K.bars(el, {
      ariaLabel: `Ride-fee revenue by ride type in ${AREA_NAME[revArea]}, actual vs old prices.`,
      series: [{ name: "At old prices", color: "var(--ref)" }, { name: "Actual, new prices", color: "var(--c1)" }],
      cats: rs.map((r) => ({ label: r.segment, values: [r.cf_revenue, r.revenue], tip: `${fmt.num(r.trips)} rides (vs. ${fmt.num(r.cf_trips)} at old prices)` })),
      fmt: fmt.money,
    });
    const rev = rs.reduce((a, r) => a + r.revenue, 0), cf = rs.reduce((a, r) => a + r.cf_revenue, 0);
    const tr = rs.reduce((a, r) => a + r.trips, 0), ctr = rs.reduce((a, r) => a + r.cf_trips, 0);
    const casual = rs.filter((r) => r.segment.startsWith("Casual")).reduce((a, r) => a + r.revenue - r.cf_revenue, 0);
    const t = $("revenue-takeaway"); t.replaceChildren(h("strong", { text: `${revArea === "All" ? "Whole region" : AREA_NAME[revArea]}: ` }),
      `${fmt.spct((rev / cf - 1) * 100, 0)} money (${fmt.money(rev)} vs. ${fmt.money(cf)}) from ${fmt.spct((tr / ctr - 1) * 100, 0)} rides. Casual riders brought ${fmt.money(casual)} of the extra ${fmt.money(rev - cf)}.`);
    $("revenue-table").replaceChildren(K.dataTable(`Ride-fee revenue, Aug 1–28, 2025, ${AREA_NAME[revArea]}`, [
      { label: "Ride type", get: (r) => r.segment }, { label: "Actual revenue", num: true, get: (r) => "$" + fmt.num(r.revenue) },
      { label: "At old prices", num: true, get: (r) => "$" + fmt.num(r.cf_revenue) }, { label: "Revenue change", num: true, get: (r) => r.cf_revenue ? fmt.spct((r.revenue / r.cf_revenue - 1) * 100, 0) : "" },
      { label: "Rides", num: true, get: (r) => fmt.num(r.trips) }, { label: "Rides at old prices", num: true, get: (r) => fmt.num(r.cf_trips) }], rs));
  }
  $("revenue-controls").append(K.seg("Area", [["All", "Whole region"], ["DC", "DC"], ["MD", "Maryland"], ["VA", "Virginia"]], revArea, (v) => { revArea = v; drawRevenue(); }));
  drawRevenue();

  /* ---------- 5. Simulator ---------- */
  let simArea = "MD + VA", simVer = "2-week";
  const rate = $("rate");
  $("sim-controls").append(
    K.seg("Area", [["MD + VA", "Suburbs (MD + VA)"], ["DC", "DC"]], simArea, (v) => { simArea = v; drawSim(); }),
    K.seg("Based on riders' reaction over", [["2-week", "2 weeks"], ["4-week", "4 weeks"]], simVer, (v) => { simVer = v; drawSim(); }),
  );
  $("sim-legend").append(K.legend([{ name: "Projected member e-bike revenue, 4 weeks", color: "var(--c1)" }]));
  const simWrap = h("div"); $("sim-chart").append(simWrap);
  function drawSim() {
    const key = `${simVer}|${simArea}|Member e-bike`, curve = DATA.scenarios[key], e = DATA.elasticity[key];
    const sel = +rate.value, pt = curve.find((c) => Math.abs(c.rate - sel) < 1e-9), cur = curve.find((c) => c.label === "current"), old = curve.find((c) => c.label === "old");
    $("rate-val").textContent = `$${sel.toFixed(2)}/min`;
    const out = $("sim-out"); out.replaceChildren(
      kpi("", "Projected rides", fmt.compact(pt.trips), `${fmt.spct((pt.trips / cur.trips - 1) * 100, 0)} vs. the current $0.15 rate`),
      kpi("", "Projected revenue", fmt.money(pt.revenue), `${fmt.spct((pt.revenue / cur.revenue - 1) * 100, 0)} vs. the current $0.15 rate`),
      kpi("", "Price sensitivity (elasticity)", e.toFixed(2), Math.abs(e) < 1 ? "Mild: raising the price brings in more money" : "Strong: raising the price loses money"),
    );
    simWrap.replaceChildren(); const el = h("div", { class: "chart" }); simWrap.append(el);
    K.lineChart(el, {
      ariaLabel: `Projected member e-bike revenue by per-minute rate in ${AREA_NAME[simArea]}, using the ${simVer} response.`,
      height: 300, zero: true,
      series: [{ name: "Projected revenue", color: "var(--c1)", pts: curve.map((c) => [c.rate, c.revenue]) }],
      dots: [
        { x: old.rate, y: old.revenue, color: "var(--ref)", label: "Old $0.10", r: 5, dy: -12 },
        { x: cur.rate, y: cur.revenue, color: "var(--ink)", label: "Current $0.15", r: 5, dy: 22 },
        ...(Math.abs(sel - 0.15) > 1e-9 && Math.abs(sel - 0.10) > 1e-9 ? [{ x: sel, y: pt.revenue, color: "var(--c1)", label: "Your rate", r: 6, dy: -14, anchor: sel > 0.19 ? "end" : "start", dx: sel > 0.19 ? -10 : 10 }] : []),
      ],
      xFmt: (x) => `$${x.toFixed(2)} per minute`, xTickFmt: (x) => `$${x.toFixed(2)}`, xTicks: (n) => (n ? [0.08, 0.12, 0.16, 0.2] : [0.08, 0.1, 0.12, 0.14, 0.16, 0.18, 0.2, 0.22]),
      yFmt: fmt.money, yTickFmt: fmt.money, left: 58,
      tipNote: (x) => { const c = curve.find((q) => q.rate === x); return `${fmt.num(c.trips)} projected rides`; },
    });
    const rising = curve.at(-1).revenue > curve[0].revenue;
    const t = $("sim-takeaway"); t.replaceChildren(h("strong", { text: `${AREA_NAME[simArea]}: ` }),
      rising ? `riders react only mildly, so a higher rate keeps bringing in more money, even as rides fall.`
        : `riders react strongly, so every increase loses money. The current $0.15 rate is already past the point where raising it pays off.`);
    $("sim-table").replaceChildren(K.dataTable(`Projected member e-bike rides and revenue by rate, ${AREA_NAME[simArea]}, ${simVer} response`, [
      { label: "Rate per minute", get: (c) => `$${c.rate.toFixed(2)}${c.label ? ` (${c.label})` : ""}` }, { label: "Projected rides", num: true, get: (c) => fmt.num(c.trips) },
      { label: "Projected revenue", num: true, get: (c) => "$" + fmt.num(c.revenue) }], curve));
  }
  rate.addEventListener("input", drawSim);
  drawSim();

  /* ---------- 6. Surge ---------- */
  const sg = DATA.surge.find((x) => x.comparison.startsWith("DC vs MD + VA") && x.segment === "Member classic");
  $("surge-kpi").append(h("p", { class: "value", text: fmt.spct(sg.est, 1) }),
    h("p", { class: "note", text: `95% interval ${fmt.spct(sg.lo, 1)} to ${fmt.spct(sg.hi, 1)}, not statistically significant: once prices are accounted for, DC tracked the suburbs through August.` }));
})();
