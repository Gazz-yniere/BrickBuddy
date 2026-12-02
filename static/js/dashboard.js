/* Accueil : les donuts de la collection, dessinés par Highcharts en local.
   Les couleurs viennent de variables.css, sans CDN ni teintes codées en dur. */

const dashboardCharts = [];
let dashboardChartsPlayed = false;

function chartColors() {
  const root = getComputedStyle(document.documentElement);
  const token = (name) => root.getPropertyValue(name).trim();
  return {
    green: token("--found-color"),
    orange: token("--missing-color"),
    teal: token("--chart-teal"),
    slate: token("--chart-slate"),
    olive: token("--chart-olive"),
    gold: token("--chart-gold"),
    coral: token("--chart-coral"),
    ink: token("--ink"),
    onSlice: token("--on-found"),
    muted: token("--muted"),
    tile: token("--dash-tile"),
    track: token("--chart-track"),
    line: token("--line"),
  };
}

function chartBase(colors, animate) {
  return {
    chart: {
      backgroundColor: "transparent",
      spacing: [2, 2, 2, 2],
      animation: animate ? { duration: 260 } : false,
      style: { fontFamily: '"DM Sans", sans-serif', color: colors.muted },
    },
    credits: { enabled: false },
    title: { text: null },
    legend: { enabled: false },
    tooltip: {
      backgroundColor: colors.tile,
      borderColor: colors.line,
      style: { color: colors.ink, fontSize: "12px" },
    },
    plotOptions: {
      series: { borderWidth: 0, animation: animate ? { duration: 300 } : false },
    },
  };
}

/* Étiquettes des parts : le pourcentage en gras, en encre sombre posée
   directement sur la couleur de la part, centré dans l'anneau. Les parts trop
   fines n'en ont pas : leur détail apparaît au centre au survol. */
function donutDataLabels(colors) {
  return {
    enabled: true,
    distance: -24,
    connectorWidth: 0,
    crop: false,
    overflow: "allow",
    formatter() {
      if (this.point.options.empty || this.percentage < 8) {
        return "";
      }
      // Espace fine insécable avant « % » : la règle française, en plus étroit.
      return `${Highcharts.numberFormat(this.percentage, 0)}\u202f%`;
    },
    style: { color: colors.onSlice, fontSize: "12px", fontWeight: "700", textOutline: "none" },
  };
}

/* Marge gardée autour de l'anneau : le halo du survol reste dans le cadre. */
const DONUT_HALO = 5;

function donutSize(element) {
  const room = Math.max(100, Math.min(element.clientWidth - 8, element.clientHeight - 8, 180));
  // Le halo du survol doit tenir dans le cadre, sur la plus petite dimension.
  const frame = Math.min(element.clientWidth, element.clientHeight) - 2 * (DONUT_HALO + 3);
  return Math.max(96, Math.min(room, frame));
}

/* Détail d'une part affiché au centre de l'anneau, à la place du résumé :
   rien ne flotte par-dessus le donut. */
function donutHoverLabel(wrap) {
  let label = wrap.querySelector(".dash-chart-hover");
  if (!label) {
    label = document.createElement("span");
    label.className = "dash-chart-hover";
    label.setAttribute("aria-hidden", "true");
    label.hidden = true;
    wrap.append(label);
  }
  return label;
}

function showDonutDetail(label, point) {
  const name = document.createElement("small");
  name.textContent = String(point.name).replace(/ · \d[\d\s]*$/, "");
  const value = document.createElement("strong");
  value.textContent = `${Highcharts.numberFormat(point.y, 0, ",", " ")}`;
  const share = document.createElement("small");
  share.textContent = `${Highcharts.numberFormat(point.percentage, 0)} %`;
  label.replaceChildren(name, value, share);
  label.hidden = false;
}

function donutOptions(element, colors, animate) {
  const center = element.parentElement.querySelector(".dash-chart-center");
  const detail = donutHoverLabel(element.parentElement);
  const options = chartBase(colors, animate);
  options.chart.type = "pie";
  options.chart.spacing = [DONUT_HALO, DONUT_HALO, DONUT_HALO, DONUT_HALO];
  // Le détail d'une part s'affiche au centre de l'anneau (showDonutDetail) :
  // la bulle flottante est coupée pour ne jamais recouvrir le centre.
  options.tooltip = {
    enabled: false,
    backgroundColor: colors.tile,
    borderColor: colors.line,
    headerFormat: "",
    pointFormat: "{point.name} · {point.y} ({point.percentage:.0f} %)",
    style: { color: colors.ink, fontSize: "12px" },
  };
  options.plotOptions.pie = {
    states: {
      hover: { brightness: 0.06, halo: { size: DONUT_HALO, opacity: 0.3 } },
      inactive: { enabled: false },
    },
    point: {
      events: {
        mouseOver() {
          if (this.options.empty) {
            return;
          }
          center?.classList.add("is-hidden");
          showDonutDetail(detail, this);
        },
        mouseOut() {
          center?.classList.remove("is-hidden");
          detail.hidden = true;
        },
      },
    },
  };
  const size = donutSize(element);
  options.series = [{
    type: "pie",
    size,
    center: ["50%", "50%"],
    innerSize: "62%",
    borderWidth: 2,
    borderColor: colors.tile,
    dataLabels: donutDataLabels(colors),
  }];
  // Au milieu de l'anneau : innerSize vaut 62 %, l'anneau fait 19 % du diamètre.
  options.series[0].dataLabels.distance = -Math.round(size * 0.19 / 2);
  return options;
}

function completionChart(element, data, colors, animate) {
  const options = donutOptions(element, colors, animate);
  const total = Number(data.total) || 0;
  const complete = Math.min(Math.max(Number(data.complete) || 0, 0), total);
  const remaining = total - complete;
  const points = [];
  if (complete) {
    points.push({ name: `Complets · ${complete}`, y: complete, color: colors.green });
  }
  if (remaining) {
    points.push({ name: `À finaliser · ${remaining}`, y: remaining, color: colors.orange });
  }
  if (!total) {
    points.push({ name: "Aucun set", y: 1, color: colors.track, empty: true });
  }
  options.series[0].data = points;
  return Highcharts.chart(element, options);
}

function piecesChart(element, data, colors, animate) {
  const options = donutOptions(element, colors, animate);
  const palette = [colors.green, colors.teal, colors.orange];
  const points = data.labels.flatMap((name, index) => data.values[index] > 0
    ? [{ name, y: data.values[index], color: palette[index] }]
    : []);
  if (!points.length) {
    points.push({ name: "Aucune pièce", y: 1, color: colors.track, empty: true });
  }
  options.series[0].data = points;
  return Highcharts.chart(element, options);
}

function themesChart(element, data, colors, animate) {
  const options = donutOptions(element, colors, animate);
  const palette = [colors.teal, colors.slate, colors.olive, colors.gold, colors.coral];
  options.series[0].data = data.length
    ? data.map((theme, index) => ({
        name: theme.name,
        y: theme.count,
        color: palette[index % palette.length],
      }))
    : [{ name: "Aucun thème", y: 1, color: colors.track, empty: true }];
  return Highcharts.chart(element, options);
}

/* Valeur estimée : une petite courbe en aire, un point par jour relevé. */
function valueChart(element, points, colors, animate) {
  const options = chartBase(colors, animate);
  const days = points.map((point) => `${point.date.slice(8, 10)}/${point.date.slice(5, 7)}`);
  // Même vert que les chiffres de la carte « Valeur estimée ».
  const line = colors.green;
  options.chart.type = "areaspline";
  options.chart.spacing = [6, 4, 2, 4];
  options.xAxis = {
    categories: days,
    labels: { enabled: false },
    lineWidth: 0,
    tickLength: 0,
    crosshair: { width: 1, color: colors.line },
  };
  options.yAxis = {
    title: { text: null },
    labels: { enabled: false },
    gridLineWidth: 0,
    startOnTick: false,
    endOnTick: false,
    minPadding: 0.15,
    maxPadding: 0.15,
  };
  options.tooltip = {
    backgroundColor: colors.tile,
    borderColor: colors.line,
    headerFormat: "{point.key} · ",
    pointFormat: "<b>{point.y:.0f} €</b>",
    style: { color: colors.ink, fontSize: "12px" },
  };
  options.plotOptions.areaspline = {
    // Sans seuil, l'axe suit les valeurs relevées au lieu de partir de 0 € :
    // une variation de quelques euros reste visible.
    threshold: null,
    lineWidth: 2,
    color: line,
    fillColor: {
      linearGradient: { x1: 0, y1: 0, x2: 0, y2: 1 },
      stops: [
        [0, Highcharts.color(line).setOpacity(0.3).get("rgba")],
        [1, Highcharts.color(line).setOpacity(0).get("rgba")],
      ],
    },
    marker: { enabled: false, radius: 3, states: { hover: { enabled: true } } },
  };
  options.series = [{
    name: "Valeur estimée",
    data: points.map((point) => Number(point.amount) || 0),
  }];
  return Highcharts.chart(element, options);
}

function renderDashboardCharts() {
  if (!window.Highcharts) {
    return;
  }
  dashboardCharts.splice(0).forEach((chart) => chart.destroy());
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const animate = !reduced && !dashboardChartsPlayed;
  dashboardChartsPlayed = true;
  const colors = chartColors();
  const builders = {
    completion: completionChart,
    pieces: piecesChart,
    themes: themesChart,
  };
  // Chaque panneau lit ses propres données : « Vérifier un set » porte les
  // deux variantes (avec et sans sets) et une seule est visible à la fois.
  document.querySelectorAll("[data-charts]").forEach((host) => {
    if (host.offsetParent === null) {
      return; // panneau masqué : un graphique mesurerait une largeur nulle
    }
    const source = host.querySelector("[data-chart-data]") || document.getElementById("dash-chart-data");
    if (!source) {
      return;
    }
    let data;
    try {
      data = JSON.parse(source.textContent);
    } catch (error) {
      return;
    }
    host.querySelectorAll("[data-chart]").forEach((element) => {
      const build = builders[element.dataset.chart];
      const values = data[element.dataset.chart];
      if (build && values !== undefined && values !== null) {
        dashboardCharts.push(build(element, values, colors, animate));
      }
    });
    const valueHost = host.querySelector("[data-value-chart]");
    const valueSource = host.querySelector("#dash-value-data");
    if (valueHost && valueSource) {
      try {
        dashboardCharts.push(valueChart(valueHost, JSON.parse(valueSource.textContent), colors, animate));
      } catch (error) {
        valueHost.hidden = true;
      }
    }
  });
}

document.addEventListener("DOMContentLoaded", renderDashboardCharts);
document.addEventListener("page-updated", renderDashboardCharts);
document.addEventListener("verify-mode-changed", renderDashboardCharts);
