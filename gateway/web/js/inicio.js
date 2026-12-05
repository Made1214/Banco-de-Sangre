// Navegación entre secciones, tablero de Inicio y estado de los
// microservicios. Se carga al final, cuando ya existen las funciones
// de las demás secciones (donantes.js, inventario.js, ...).

// Qué cargar cada vez que se abre una sección
const CARGAR_SECCION = {
  inicio: cargarInicio,
  donantes: buscarDonantes,
  inventario: () => { cargarExistencias(); buscarMovimientos(); },
  solicitudes: buscarSolicitudes,
  alertas: buscarAlertas,
  acerca: revisarServicios
};

// Muestra una sección, oculta las demás y marca su botón en el menú
function mostrarSeccion(nombre) {
  document.querySelectorAll(".seccion").forEach(s => s.classList.remove("visible"));
  document.querySelectorAll(".menu button").forEach(b => b.classList.remove("activo"));
  document.getElementById("seccion-" + nombre).classList.add("visible");
  document.getElementById("boton-" + nombre).classList.add("activo");
  window.scrollTo(0, 0);
  CARGAR_SECCION[nombre]();
}


// Estado de los microservicios
// Cada servicio tiene la ruta /<servicio>/salud. Si responde 200 está
// activo; si el contenedor está detenido, el gateway devuelve 503.
const SERVICIOS = ["donantes", "inventario", "solicitudes", "alertas"];

async function revisarServicios() {
  const caidos = [];
  await Promise.all(SERVICIOS.map(async nombre => {
    const celda = document.getElementById("estado-" + nombre);
    celda.innerHTML = pildora("Consultando...", "neutro");
    const salud = await intentarApi("GET", "/" + nombre + "/salud");
    if (salud === null) {
      caidos.push(nombre);
      celda.innerHTML = pildora("No disponible", "aviso");
    } else {
      celda.innerHTML = pildora("Activo", "ok");
    }
  }));

  // Resumen en la barra lateral
  const activos = SERVICIOS.length - caidos.length;
  const color = caidos.length === 0 ? "verde" : "ambar";
  document.getElementById("estado-servicios").innerHTML =
    `<i class="punto ${color}"></i>`
    + activos + " de " + SERVICIOS.length + " servicios activos";

  // Aviso en Inicio cuando algún servicio no responde
  const texto = caidos.length === 1
    ? "El servicio de " + caidos[0] + " no responde. Sus datos no se muestran mientras tanto."
    : "No responden los servicios de " + caidos.join(", ") + ". Sus datos no se muestran mientras tanto.";
  document.getElementById("aviso-inicio-texto").textContent = texto;
  mostrar("aviso-inicio", caidos.length > 0);
}


// Tablero de Inicio
// Cada dato viene de un servicio distinto. Se usa intentarApi para que,
// si un servicio está caído, el resto del tablero se vea igual.
async function cargarInicio() {
  document.getElementById("fecha-hoy").textContent = "Resumen del banco · "
    + new Date().toLocaleDateString("es-PA", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  revisarServicios();
  contarAlertasActivas();

  ["inicio-tipos", "inicio-alertas", "inicio-solicitudes"].forEach(id => {
    document.getElementById(id).innerHTML = textoCargando("Cargando...");
  });

  const hoy = fechaDeHoy();
  const [donantes, existencias, alertas, solicitudesHoy, recientes] = await Promise.all([
    intentarApi("GET", "/donantes?limit=1000"),
    intentarApi("GET", "/inventario"),
    intentarApi("GET", "/alertas?limit=1000"),             // por defecto solo las abiertas
    intentarApi("GET", "/solicitudes" + armarConsulta({ desde: hoy, hasta: hoy, limit: 1000 })),
    intentarApi("GET", "/solicitudes?limit=5")              // la API las ordena de la más nueva a la más vieja
  ]);

  mostrarIndicadores(donantes, existencias, alertas, solicitudesHoy);
  mostrarTiposInicio(existencias);
  mostrarAlertasInicio(alertas);
  mostrarSolicitudesInicio(recientes);
}

function indicador(titulo, valor, detalle, critico) {
  return `
    <div class="indicador">
      <span class="indicador-titulo">${titulo}</span>
      <span class="indicador-valor ${critico ? "critico" : ""}">${valor}</span>
      <span class="indicador-sub">${detalle}</span>
    </div>`;
}

function mostrarIndicadores(donantes, existencias, alertas, solicitudesHoy) {
  const noDisponible = "Servicio no disponible";
  const tarjetas = [];

  if (donantes) {
    const activos = donantes.filter(d => d.estado === "Activo").length;
    tarjetas.push(indicador("Donantes activos", activos, donantes.length + " registrados en total"));
  } else {
    tarjetas.push(indicador("Donantes activos", "—", noDisponible));
  }

  if (existencias) {
    const total = existencias.reduce((suma, e) => suma + e.cantidad_disponible, 0);
    const bajos = existencias.filter(e => e.cantidad_disponible < e.nivel_minimo).length;
    tarjetas.push(indicador("Unidades disponibles", total,
      bajos === 0 ? "Todos los tipos sobre el mínimo" : bajos + " de " + existencias.length + " tipos bajo el mínimo"));
  } else {
    tarjetas.push(indicador("Unidades disponibles", "—", noDisponible));
  }

  if (alertas) {
    const activas = alertas.filter(a => a.estado === "Activa");
    const atendidas = alertas.length - activas.length;
    tarjetas.push(indicador("Alertas sin atender", activas.length,
      atendidas + " atendidas, en espera de reposición", activas.length > 0));
  } else {
    tarjetas.push(indicador("Alertas sin atender", "—", noDisponible));
  }

  if (solicitudesHoy) {
    const contar = estado => solicitudesHoy.filter(s => s.estado === estado).length;
    tarjetas.push(indicador("Solicitudes de hoy", solicitudesHoy.length,
      contar("Aprobada") + " aprobadas · " + contar("Rechazada") + " rechazadas · " + contar("Pendiente") + " pendientes"));
  } else {
    tarjetas.push(indicador("Solicitudes de hoy", "—", noDisponible));
  }

  document.getElementById("indicadores").innerHTML = tarjetas.join("");
}

// Una tarjeta por tipo sanguíneo con su barra de nivel
function mostrarTiposInicio(existencias) {
  const caja = document.getElementById("inicio-tipos");
  if (existencias === null) {
    caja.innerHTML = bloqueServicioCaido("inventario", "cargarInicio()");
    return;
  }
  caja.innerHTML = `<div class="tipos">${existencias.map(e => {
    const situacion = situacionExistencia(e.cantidad_disponible, e.nivel_minimo);
    return `
      <div class="tipo-tarjeta ${situacion.tarjeta}">
        <div class="tipo-fila">
          <span class="tipo-nombre">${escapar(e.tipo_sanguineo)}</span>
          ${pildora(situacion.texto, situacion.clase)}
        </div>
        <div><span class="tipo-cantidad">${e.cantidad_disponible}</span>
             <span class="pequeno-gris">unid. · mín. ${e.nivel_minimo}</span></div>
        ${barraNivel(e.cantidad_disponible, e.nivel_minimo)}
      </div>`;
  }).join("")}</div>`;
}

function mostrarAlertasInicio(alertas) {
  const caja = document.getElementById("inicio-alertas");
  if (alertas === null) {
    caja.innerHTML = bloqueServicioCaido("alertas", "cargarInicio()");
    return;
  }
  if (alertas.length === 0) {
    caja.innerHTML = bloqueSinDatos("Sin alertas abiertas", "Todas las existencias están sobre su nivel mínimo.");
    return;
  }
  // Primero las que nadie ha atendido
  const ordenadas = alertas.filter(a => a.estado === "Activa").concat(alertas.filter(a => a.estado !== "Activa"));
  caja.innerHTML = ordenadas.slice(0, 5).map(a => `
    <div class="lista-fila">
      <span class="tipo-cuadro">${escapar(a.tipo_sanguineo)}</span>
      <div class="texto">
        <b>${a.cantidad_detectada} de ${a.nivel_minimo} unidades</b>
        <span class="pequeno-gris">Generada ${fechaCorta(a.fecha_generacion)}</span>
      </div>
      ${a.estado === "Activa"
        ? `<button class="secundario pequeno" onclick="mostrarSeccion('alertas')">Atender</button>`
        : pildora(a.estado)}
    </div>`).join("");
}

function mostrarSolicitudesInicio(solicitudes) {
  const caja = document.getElementById("inicio-solicitudes");
  if (solicitudes === null) {
    caja.innerHTML = bloqueServicioCaido("solicitudes", "cargarInicio()");
    return;
  }
  if (solicitudes.length === 0) {
    caja.innerHTML = bloqueSinDatos("Sin solicitudes", "Todavía no se ha registrado ninguna solicitud.");
    return;
  }
  caja.innerHTML = solicitudes.map(s => `
    <div class="lista-fila">
      <span class="tipo-cuadro">${escapar(s.tipo_sanguineo_receptor)}</span>
      <div class="texto">
        <b>${escapar(s.nombre_receptor)} · ${s.cantidad_unidades} unid.</b>
        <span class="pequeno-gris">${escapar(s.solicitante)} · ${escapar(s.prioridad)} · ${fechaCorta(s.fecha_solicitud)}</span>
      </div>
      ${pildora(s.estado)}
    </div>`).join("");
}


// Vista por rol ("Ver como")
// Muestra solo las secciones y acciones de cada actor según los casos de
// uso (CU-01 a CU-11). Es un filtro visual: no hay inicio de sesión y la
// API sigue respondiendo a cualquiera, igual que desde Swagger.
const SECCION_POR_DEFECTO = { registro: "donantes", admin: "inventario", solicitante: "solicitudes" };

function cambiarRol(rol) {
  document.body.dataset.rol = rol;
  localStorage.setItem("rol", rol);
  // Si la sección abierta no le corresponde al rol, ir a la suya
  const abierta = document.querySelector(".seccion.visible");
  if (abierta && abierta.offsetParent === null) {
    mostrarSeccion(SECCION_POR_DEFECTO[rol] || "inicio");
  }
}


// Al abrir la página: llenar los selects de tipos, aplicar el rol guardado y mostrar Inicio
llenarSelectsDeTipos();
const rolGuardado = localStorage.getItem("rol") || "todos";
document.getElementById("selector-rol").value = rolGuardado;
document.body.dataset.rol = rolGuardado;
mostrarSeccion("inicio");
