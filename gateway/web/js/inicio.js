// lo que se carga al abrir cada seccion del menu
const CARGAR_SECCION = {
  inicio: cargarInicio,
  donantes: buscarDonantes,
  inventario: () => { cargarExistencias(); buscarMovimientos(); },
  solicitudes: buscarSolicitudes,
  alertas: buscarAlertas,
  acerca: revisarServicios
};

function mostrarSeccion(nombre) {
  document.querySelectorAll(".seccion").forEach(s => s.classList.remove("visible"));
  document.querySelectorAll(".menu button").forEach(b => b.classList.remove("activo"));
  document.getElementById("seccion-" + nombre).classList.add("visible");
  document.getElementById("boton-" + nombre).classList.add("activo");
  window.scrollTo(0, 0);
  CARGAR_SECCION[nombre]();
}

const SERVICIOS = ["donantes", "inventario", "solicitudes", "alertas", "usuarios"];

// consulta /salud de cada servicio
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

  const activos = SERVICIOS.length - caidos.length;
  const color = caidos.length === 0 ? "verde" : "ambar";
  document.getElementById("estado-servicios").innerHTML =
    `<i class="punto ${color}"></i>`
    + activos + " de " + SERVICIOS.length + " servicios activos";

  const texto = caidos.length === 1
    ? "El servicio de " + caidos[0] + " no responde. Sus datos no se muestran mientras tanto."
    : "No responden los servicios de " + caidos.join(", ") + ". Sus datos no se muestran mientras tanto.";
  document.getElementById("aviso-inicio-texto").textContent = texto;
  mostrar("aviso-inicio", caidos.length > 0);
}

async function cargarInicio() {
  document.getElementById("fecha-hoy").textContent = "Resumen del banco · "
    + new Date().toLocaleDateString("es-PA", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  revisarServicios();
  if (rolActual() === "admin") {
    contarAlertasActivas();
  }

  ["inicio-tipos", "inicio-alertas", "inicio-solicitudes"].forEach(id => {
    document.getElementById(id).innerHTML = textoCargando("Cargando...");
  });

  // solo se consulta lo que el rol puede ver; lo demas queda undefined y no se muestra
  const rol = rolActual();
  const pedir = (roles, ruta) => roles.includes(rol) ? intentarApi("GET", ruta) : undefined;

  const hoy = fechaDeHoy();
  const [donantes, existencias, alertas, solicitudesHoy, recientes] = await Promise.all([
    pedir(["registro"], "/donantes?limit=1000"),
    pedir(["registro", "admin"], "/inventario"),
    pedir(["admin"], "/alertas?limit=1000"),
    pedir(["solicitante"], "/solicitudes" + armarConsulta({ desde: hoy, hasta: hoy, limit: 1000 })),
    pedir(["solicitante"], "/solicitudes?limit=5")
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

// undefined: el rol no ve ese dato. null: el servicio no respondio
function mostrarIndicadores(donantes, existencias, alertas, solicitudesHoy) {
  const noDisponible = "Servicio no disponible";
  const tarjetas = [];

  if (donantes) {
    const activos = donantes.filter(d => d.estado === "Activo").length;
    tarjetas.push(indicador("Donantes activos", activos, donantes.length + " registrados en total"));
  } else if (donantes === null) {
    tarjetas.push(indicador("Donantes activos", "—", noDisponible));
  }

  if (existencias) {
    const total = existencias.reduce((suma, e) => suma + e.cantidad_disponible, 0);
    const bajos = existencias.filter(e => e.cantidad_disponible < e.nivel_minimo).length;
    tarjetas.push(indicador("Unidades disponibles", total,
      bajos === 0 ? "Todos los tipos sobre el mínimo" : bajos + " de " + existencias.length + " tipos bajo el mínimo"));
  } else if (existencias === null) {
    tarjetas.push(indicador("Unidades disponibles", "—", noDisponible));
  }

  if (alertas) {
    const activas = alertas.filter(a => a.estado === "Activa");
    const atendidas = alertas.length - activas.length;
    tarjetas.push(indicador("Alertas sin atender", activas.length,
      atendidas + " atendidas, en espera de reposición", activas.length > 0));
  } else if (alertas === null) {
    tarjetas.push(indicador("Alertas sin atender", "—", noDisponible));
  }

  if (solicitudesHoy) {
    const contar = estado => solicitudesHoy.filter(s => s.estado === estado).length;
    tarjetas.push(indicador("Solicitudes de hoy", solicitudesHoy.length,
      contar("Aprobada") + " aprobadas · " + contar("Rechazada") + " rechazadas · " + contar("Pendiente") + " pendientes"));
  } else if (solicitudesHoy === null) {
    tarjetas.push(indicador("Solicitudes de hoy", "—", noDisponible));
  }

  document.getElementById("indicadores").innerHTML = tarjetas.join("");
}

function mostrarTiposInicio(existencias) {
  const caja = document.getElementById("inicio-tipos");
  if (existencias === undefined) {
    return;
  }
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
  if (alertas === undefined) {
    return;
  }
  if (alertas === null) {
    caja.innerHTML = bloqueServicioCaido("alertas", "cargarInicio()");
    return;
  }
  if (alertas.length === 0) {
    caja.innerHTML = bloqueSinDatos("Sin alertas abiertas", "Todas las existencias están sobre su nivel mínimo.");
    return;
  }
  const ordenadas = alertas.filter(a => a.estado === "Activa").concat(alertas.filter(a => a.estado !== "Activa"));
  caja.innerHTML = ordenadas.slice(0, 5).map(a => `
    <div class="lista-fila">
      <span class="tipo-cuadro">${escapar(a.tipo_sanguineo)}</span>
      <div class="texto">
        <b>${a.cantidad_detectada} de ${a.nivel_minimo} unidades</b>
        <span class="pequeno-gris">Generada ${fechaCorta(a.fecha_generacion)}</span>
      </div>
      ${pildora(a.estado)}
      ${a.estado === "Activa"
        ? `<button class="secundario pequeno" data-roles="admin" onclick="mostrarSeccion('alertas')">Atender</button>`
        : ""}
    </div>`).join("");
}

function mostrarSolicitudesInicio(solicitudes) {
  const caja = document.getElementById("inicio-solicitudes");
  if (solicitudes === undefined) {
    return;
  }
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

// al abrir la pagina: si ya hay sesion se entra directo, si no se pide el login
llenarSelectsDeTipos();
localStorage.removeItem("rol");
if (sessionStorage.getItem("token")) {
  entrar();
} else {
  cerrarSesion();
}
