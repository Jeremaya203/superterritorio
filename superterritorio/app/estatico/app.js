/* superterritorio · interfaz local. Sin dependencias salvo Leaflet (empaquetado). */
(() => {
  "use strict";

  const MAX_BYTES = 200 * 1024 * 1024;
  const EXT = ["png", "jpg", "jpeg", "tif", "tiff", "gif", "bmp", "webp", "pdf"];
  const $ = (id) => document.getElementById(id);
  const num = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 1 });
  const num0 = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });

  const el = {
    entrada: $("entrada"), proceso: $("proceso"), panel: $("panel"), zona: $("zona"), archivo: $("archivo"),
    aviso: $("aviso"), opciones: $("opciones"), reintentar: $("reintentar"), vivo: $("vivo"),
    procesoNombre: $("proceso-nombre"), procesoImg: $("proceso-img"), procesoSeg: $("proceso-seg"),
    pasos: $("pasos"), opacidad: $("opacidad"), opacidadValor: $("opacidad-valor"), sinRed: $("sin-red"),
  };

  let archivoActual = null;   // File: se conserva para reintentar con otras opciones
  let sondeo = null;
  let mapa = null, capaBase = null, superpuesta = null, capaPuntos = null, imagenPlana = null;
  let teselasOk = 0, teselasMal = 0;
  const marcadores = [];
  let radio = 6;

  /* ------------------------------------------------------------ mapa base */
  function iniciarMapa() {
    if (!window.L) return;
    mapa = L.map("mapa", {
      zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false,
      boxZoom: false, keyboard: false, touchZoom: false, worldCopyJump: true, zoomSnap: 1,
    }).setView([4.4, -74.2], 6);
    mapa.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
    L.control.zoom({ position: "topright", zoomInTitle: "Acercar", zoomOutTitle: "Alejar" }).addTo(mapa);
    capaBase = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, crossOrigin: false,
      attribution: '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
    }).addTo(mapa);
    capaBase.on("tileload", () => { teselasOk++; el.sinRed.hidden = true; });
    capaBase.on("tileerror", () => { teselasMal++; revisarRed(); });
    capaPuntos = L.layerGroup().addTo(mapa);
  }

  function revisarRed() {
    const sinRed = teselasOk === 0 && teselasMal >= 3;
    el.sinRed.hidden = !(sinRed && document.body.dataset.fase === "resultado" && superpuesta);
  }

  function interaccion(activa) {
    if (!mapa) return;
    for (const h of ["dragging", "scrollWheelZoom", "doubleClickZoom", "boxZoom", "keyboard", "touchZoom"]) {
      activa ? mapa[h].enable() : mapa[h].disable();
    }
  }

  /* ------------------------------------------------------------ fases */
  function fase(nombre) {
    document.body.dataset.fase = nombre;
    el.entrada.hidden = nombre !== "inicio";
    el.proceso.hidden = nombre !== "proceso";
    el.panel.hidden = nombre !== "resultado";
    interaccion(nombre === "resultado");
  }

  function anunciar(texto) { el.vivo.textContent = texto; }

  function avisar(texto) {
    el.aviso.textContent = texto;
    el.aviso.hidden = !texto;
    if (texto) el.aviso.scrollIntoView({ block: "nearest" });
  }

  /* ------------------------------------------------------------ entrada */
  function elegir(archivo) {
    avisar("");
    if (!archivo) return;
    const ext = (archivo.name.split(".").pop() || "").toLowerCase();
    if (!EXT.includes(ext) && !(archivo.type || "").startsWith("image/")) {
      avisar("Ese tipo de archivo no lo leo. Prueba con PNG, JPEG, TIFF o PDF.");
      return;
    }
    if (archivo.size > MAX_BYTES) {
      avisar("El archivo pasa de 200 MB. Prueba con una versión más liviana o una sola página.");
      return;
    }
    archivoActual = archivo;
    enviar(archivo);
  }

  el.zona.addEventListener("click", () => el.archivo.click());
  el.zona.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); el.archivo.click(); }
  });
  el.archivo.addEventListener("change", () => { elegir(el.archivo.files[0]); el.archivo.value = ""; });
  el.reintentar.addEventListener("click", () => { if (archivoActual) enviar(archivoActual); });

  // Pegar desde el portapapeles
  document.addEventListener("paste", (e) => {
    if (document.body.dataset.fase === "proceso") return;
    const datos = e.clipboardData;
    if (!datos) return;
    let f = datos.files && datos.files[0];
    if (!f) {
      for (const it of datos.items || []) {
        if (it.kind === "file") { f = it.getAsFile(); break; }
      }
    }
    if (!f) {
      const enCampo = e.target.closest && e.target.closest("input, select, textarea");
      if (!enCampo && document.body.dataset.fase === "inicio") {
        avisar("Lo que pegaste no es una imagen. Copia el mapa (no su enlace) y vuelve a pegarlo.");
      }
      return;
    }
    e.preventDefault();
    if (!f.name || f.name === "image.png") {
      const ext = (f.type.split("/")[1] || "png").replace("jpeg", "jpg");
      f = new File([f], `pegado.${ext}`, { type: f.type });
    }
    if (document.body.dataset.fase === "resultado") limpiarResultado();
    elegir(f);
  });

  // Arrastrar y soltar en cualquier parte de la ventana
  let profundidad = 0;
  const conArchivos = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!conArchivos(e) || document.body.dataset.fase === "proceso") return;
    e.preventDefault(); profundidad++;
    document.body.classList.add("arrastrando"); el.zona.classList.add("encima");
  });
  window.addEventListener("dragover", (e) => { if (conArchivos(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => {
    profundidad = Math.max(0, profundidad - 1);
    if (!profundidad) { document.body.classList.remove("arrastrando"); el.zona.classList.remove("encima"); }
  });
  window.addEventListener("drop", (e) => {
    if (!conArchivos(e)) return;
    e.preventDefault(); profundidad = 0;
    document.body.classList.remove("arrastrando"); el.zona.classList.remove("encima");
    if (document.body.dataset.fase === "proceso") return;
    if (document.body.dataset.fase === "resultado") limpiarResultado();
    elegir(e.dataTransfer.files[0]);
  });

  /* ------------------------------------------------------------ envío y progreso */
  async function enviar(archivo) {
    avisar("");
    const datos = new FormData();
    datos.append("mapa", archivo, archivo.name);
    datos.append("pais", $("op-pais").value);
    datos.append("crs", $("op-crs").value.trim());
    datos.append("pagina", $("op-pagina").value);
    datos.append("dpi", $("op-dpi").value);
    if ($("op-sin-toponimos").checked) datos.append("sin_toponimos", "1");

    mostrarProceso(archivo);
    let r;
    try {
      r = await fetch("/api/ubicar", { method: "POST", body: datos });
    } catch {
      return falla("No pude hablar con el servidor local. ¿Sigue abierta la terminal donde corriste «superterritorio app»?");
    }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) return falla(j.error || "El servidor rechazó el archivo.");
    seguir(j.id);
  }

  function mostrarProceso(archivo) {
    el.procesoNombre.textContent = archivo.name;
    el.procesoImg.hidden = true;
    el.procesoImg.removeAttribute("src");
    if ((archivo.type || "").startsWith("image/") && !/tiff?$/i.test(archivo.name)) {
      const url = URL.createObjectURL(archivo);
      el.procesoImg.onload = () => URL.revokeObjectURL(url);
      el.procesoImg.src = url;
      el.procesoImg.hidden = false;
    }
    el.procesoSeg.textContent = "0";
    marcarPaso("leyendo");
    fase("proceso");
    $("titulo-proceso").focus({ preventScroll: true });
    anunciar(`Ubicando ${archivo.name}. Leyendo el texto del mapa.`);
  }

  const ORDEN = ["leyendo", "ajustando", "listo"];
  function marcarPaso(paso) {
    const i = ORDEN.indexOf(paso);
    for (const li of el.pasos.children) {
      const k = ORDEN.indexOf(li.dataset.paso);
      li.classList.toggle("hecho", k < i || paso === "listo" && k === i);
      li.classList.toggle("activo", k === i && paso !== "listo");
      if (k === i) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    }
  }

  function seguir(id) {
    let ultima = "";
    clearInterval(sondeo);
    const t0 = performance.now();
    sondeo = setInterval(async () => {
      el.procesoSeg.textContent = num0.format((performance.now() - t0) / 1000);
      let j;
      try {
        const r = await fetch(`/api/trabajo/${id}`, { cache: "no-store" });
        j = await r.json();
        if (!r.ok) throw new Error(j.error);
      } catch (e) {
        clearInterval(sondeo);
        return falla("Se perdió el contacto con el servidor local.");
      }
      if (j.vista && el.procesoImg.hidden) { el.procesoImg.src = j.vista; el.procesoImg.hidden = false; }
      const paso = j.etapa === "ajustando" ? "ajustando" : j.etapa === "listo" ? "listo" : "leyendo";
      if (paso !== ultima) {
        ultima = paso;
        marcarPaso(paso);
        if (paso === "ajustando") anunciar("Ajustando la georreferencia.");
      }
      if (j.etapa === "error") { clearInterval(sondeo); falla(j.error); }
      if (j.etapa === "listo") {
        clearInterval(sondeo);
        setTimeout(() => mostrarResultado(j.nombre, j.resultado), 450);
      }
    }, 500);
  }

  function falla(texto) {
    clearInterval(sondeo);
    fase("inicio");
    avisar(texto || "Algo falló.");
    el.reintentar.hidden = !archivoActual;
    anunciar(texto);
  }

  /* ------------------------------------------------------------ resultado */
  function mostrarResultado(nombre, r) {
    limpiarResultado(false);
    const ubicado = r.estado === "ubicado";
    el.panel.classList.toggle("abstencion", !ubicado);
    document.body.classList.toggle("abstencion", !ubicado || !r.superposicion);

    $("panel-etiqueta").textContent = ubicado ? "Ubicado" : "Sin ubicar";
    $("titulo-panel").textContent = ubicado ? nombre : "Prefiero no adivinar.";
    $("panel-frase").textContent = ubicado
      ? (r.metodo_llano || "")
      : `La evidencia que hay en ${nombre} no alcanza para ubicarlo con confianza, y una ubicación inventada sería peor que ninguna.`;

    cifras(r, ubicado);
    aptitud(r, ubicado);

    const motivos = $("motivos");
    motivos.replaceChildren(...r.motivos.map((m) => li(m)));
    $("motivos-titulo").textContent = ubicado ? "Advertencias" : "Por qué";
    $("bloque-motivos").hidden = !r.motivos.length;
    $("sugerencias").replaceChildren(...r.sugerencias.map((m) => li(m)));
    $("bloque-sugerencias").hidden = !r.sugerencias.length;

    // descargas
    $("descargar-zip").href = r.zip;
    $("archivos").replaceChildren(...r.archivos.map((a) => {
      const item = document.createElement("li");
      const enlace = document.createElement("a");
      enlace.href = a.url; enlace.download = a.nombre;
      enlace.innerHTML = `<span class="nombre"></span><span class="peso"></span><span class="para"></span>`;
      enlace.querySelector(".nombre").textContent = a.nombre;
      enlace.querySelector(".peso").textContent = peso(a.bytes);
      enlace.querySelector(".para").textContent = a.para;
      item.append(enlace);
      return item;
    }));

    // mapa
    const conPuntosGeo = r.puntos.some((p) => p.lat !== undefined);
    if (ubicado && r.superposicion && mapa) {
      superpuesta = L.imageOverlay(r.superposicion.url, r.superposicion.limites, {
        opacity: el.opacidad.value / 100, interactive: false, alt: `Tu mapa, ${nombre}, superpuesto en su lugar`,
      }).addTo(mapa);
      ponerPuntos(r.puntos);
      fase("resultado");
      encuadrar(L.latLngBounds(r.superposicion.limites));
      revisarRed();
    } else {
      fase("resultado");
      mostrarImagenPlana(r, nombre);
    }
    $("bloque-opacidad").hidden = !superpuesta;
    $("bloque-puntos").hidden = !r.puntos.length;
    tablaPuntos(r.puntos, conPuntosGeo);
    $("titulo-panel").focus({ preventScroll: true });
    anunciar(ubicado
      ? `Listo. ${nombre} quedó ubicado. ${r.metodo_llano || ""} Error medio: ${metros(r.error_medio_m)}.`
      : `No se ubicó ${nombre}: la evidencia no alcanza. Revisa el panel para ver por qué y qué probar.`);
  }

  const VEREDICTOS = {
    visualizar: "Para visualizar",
    superponer: "Para superponer",
    verificar: "Cumple NMAS · verifica antes de medir",
  };

  function aptitud(r, ubicado) {
    const bloque = $("bloque-aptitud");
    bloque.hidden = !(ubicado && r.aptitud);
    if (bloque.hidden) return;
    bloque.dataset.aptitud = r.aptitud;
    $("aptitud-veredicto").textContent = VEREDICTOS[r.aptitud] || r.aptitud;
    $("aptitud-texto").textContent = r.aptitud_texto || "";
  }

  function li(texto) { const x = document.createElement("li"); x.textContent = texto; return x; }

  function cifras(r, ubicado) {
    const dl = $("cifras");
    const filas = ubicado ? [
      ["Error medio", metros(r.error_medio_m),
        r.error_px != null ? `${num.format(r.error_px)} px en los puntos de control` : "en los puntos de control"],
      ["Puntos", `${r.usados}`, `usados · ${r.descartados} descartado${r.descartados === 1 ? "" : "s"}`],
      ["Sistema de coordenadas", r.crs, r.crs_nombre, "ancho mono"],
      ...(r.escala ? [["Escala del mapa", `1:${num0.format(r.escala)}`,
        r.pixel_m ? `1 px ≈ ${metros(r.pixel_m)} en el terreno` : "leída en el mapa", "ancho mono"]] : []),
    ] : [
      ["Textos leídos", num0.format(r.textos_leidos), "en la imagen"],
      ["Tiempo", `${num.format(r.segundos)} s`, `imagen de ${num0.format(r.ancho)} × ${num0.format(r.alto)} px`],
    ];
    dl.replaceChildren(...filas.map(([dt, dd, small, clase]) => {
      const d = document.createElement("div");
      if (clase && clase.includes("ancho")) d.className = "ancho";
      const t = document.createElement("dt"); t.textContent = dt;
      const v = document.createElement("dd"); v.textContent = dd ?? "—";
      if (clase && clase.includes("mono")) v.classList.add("mono");
      if (small) { const s = document.createElement("small"); s.textContent = small; v.append(s); }
      d.append(t, v);
      return d;
    }));
  }

  function metros(m) {
    if (m === null || m === undefined) return "—";
    return m >= 1000 ? `${num.format(m / 1000)} km` : `${num.format(m)} m`;
  }

  function peso(b) {
    if (b < 1024) return `${b} B`;
    if (b < 1024 * 1024) return `${num0.format(b / 1024)} KB`;
    return `${num.format(b / 1024 / 1024)} MB`;
  }

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function tipPunto(p) {
    const estado = p.usado ? "usado en el ajuste" : "descartado";
    const eje = p.eje ? ` · eje ${p.eje}` : " · lugar";
    const residuo = p.residuo_m !== null && p.residuo_m !== undefined ? `<br>residuo ${esc(metros(p.residuo_m))}` : "";
    const motivo = !p.usado && p.motivo ? `<span class="tip-motivo">${esc(p.motivo)}</span>` : "";
    return `«${esc(p.texto)}»${residuo}<br><span class="tip-estado">${estado}${eje}</span>${motivo}`;
  }

  function ponerPuntos(puntos) {
    marcadores.length = 0;
    radio = puntos.length > 20 ? 5 : 6;  // con muchos puntos, más pequeños para no tapar el mapa
    for (const p of puntos) {
      if (p.lat === undefined) { marcadores.push(null); continue; }
      const m = L.circleMarker([p.lat, p.lon], {
        radius: radio, weight: 2, color: "#140828", fillColor: p.usado ? "#22C55E" : "#F43F5E", fillOpacity: 1,
      }).bindTooltip(tipPunto(p), { className: "st-tip", direction: "top", offset: [0, -8] });
      m.on("mouseover", () => m.setStyle({ radius: 9 }));
      m.on("mouseout", () => m.setStyle({ radius: radio }));
      m.addTo(capaPuntos);
      marcadores.push(m);
    }
  }

  function tablaPuntos(puntos, geo) {
    const cuerpo = $("tabla-puntos");
    const orden = puntos.map((p, i) => [p, i]).sort((a, b) => (b[0].usado - a[0].usado));
    cuerpo.replaceChildren(...orden.map(([p, i]) => {
      const tr = document.createElement("tr");
      if (!p.usado) tr.className = "descartado";
      tr.title = p.usado ? "Usado en el ajuste" : `Descartado${p.motivo ? ": " + p.motivo : ""}`;
      for (const v of [p.texto, p.eje || "lugar", p.residuo_m === null || p.residuo_m === undefined ? "—" : metros(p.residuo_m)]) {
        const td = document.createElement("td"); td.textContent = v; tr.append(td);
      }
      const m = marcadores[i];
      if (geo && m) {
        tr.tabIndex = 0;
        const abrir = () => { m.openTooltip(); m.setStyle({ radius: 9 }); };
        const cerrar = () => { m.closeTooltip(); m.setStyle({ radius: radio }); };
        tr.addEventListener("mouseenter", abrir); tr.addEventListener("mouseleave", cerrar);
        tr.addEventListener("focus", abrir); tr.addEventListener("blur", cerrar);
        tr.addEventListener("click", () => mapa.panTo(m.getLatLng()));
        tr.addEventListener("keydown", (e) => { if (e.key === "Enter") mapa.panTo(m.getLatLng()); });
      }
      return tr;
    }));
  }

  // Zoom entero: con zoom fraccional las teselas se escalan y dejan rendijas de un píxel.
  // Se redondea hacia arriba solo si falta muy poco, para que el mapa no quede diminuto.
  function encuadrar(limites) {
    const movil = window.matchMedia("(max-width: 760px)").matches;
    const ancho = el.panel.getBoundingClientRect().width;
    const tl = L.point(movil ? [16, 70] : [40, 90]);
    const br = L.point(movil ? [16, window.innerHeight * 0.56 + 16] : [ancho + 60, 50]);
    mapa.invalidateSize();
    mapa.options.zoomSnap = 0.01;
    const exacto = mapa.getBoundsZoom(limites, false, tl.add(br));
    mapa.options.zoomSnap = 1;
    const z = Math.min(17, exacto % 1 > 0.85 ? Math.ceil(exacto) : Math.floor(exacto));
    const centro = mapa.unproject(mapa.project(limites.getCenter(), z).add(br.subtract(tl).divideBy(2)), z);
    const quieto = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    quieto ? mapa.setView(centro, z, { animate: false }) : mapa.flyTo(centro, z, { duration: 1.1 });
  }

  function mostrarImagenPlana(r, nombre) {
    imagenPlana = document.createElement("div");
    imagenPlana.className = "imagen-plana";
    const fig = document.createElement("div");
    fig.style.position = "relative";
    fig.style.maxWidth = "100%"; fig.style.maxHeight = "100%";
    const img = document.createElement("img");
    img.src = r.vista;
    img.alt = `Tu mapa, ${nombre}, sin ubicar`;
    fig.append(img);
    imagenPlana.append(fig);
    document.body.append(imagenPlana);
  }

  function limpiarResultado(volver = true) {
    if (superpuesta) { superpuesta.remove(); superpuesta = null; }
    if (capaPuntos) capaPuntos.clearLayers();
    marcadores.length = 0;
    if (imagenPlana) { imagenPlana.remove(); imagenPlana = null; }
    el.sinRed.hidden = true;
    document.body.classList.remove("abstencion");
    if (volver) fase("inicio");
  }

  el.opacidad.addEventListener("input", () => {
    el.opacidadValor.textContent = `${el.opacidad.value} %`;
    if (superpuesta) superpuesta.setOpacity(el.opacidad.value / 100);
  });

  $("otro").addEventListener("click", () => {
    limpiarResultado();
    archivoActual = null;
    el.reintentar.hidden = true;
    avisar("");
    el.zona.focus();
  });

  $("probar-opciones").addEventListener("click", () => {
    limpiarResultado();
    el.opciones.open = true;
    el.reintentar.hidden = !archivoActual;
    const campo = $("sugerencias").textContent.includes("sistema de coordenadas") ? $("op-crs") : $("op-pais");
    campo.focus();
  });

  /* ------------------------------------------------------------ arranque */
  iniciarMapa();
  fase("inicio");
})();
