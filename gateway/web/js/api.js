const TIPOS_SANGUINEOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];

// todas las peticiones pasan por el gateway y llevan el token de la sesion
async function llamarApi(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: {} };
  const token = sessionStorage.getItem("token");
  if (token) {
    opciones.headers["Authorization"] = "Bearer " + token;
  }
  if (cuerpo !== undefined) {
    opciones.headers["Content-Type"] = "application/json";
    opciones.body = JSON.stringify(cuerpo);
  }

  let respuesta;
  try {
    respuesta = await fetch(ruta, opciones);
  } catch (error) {
    const sinConexion = new Error("No se pudo conectar con el servidor.");
    sinConexion.status = 0;
    throw sinConexion;
  }

  let datos = null;
  try {
    datos = await respuesta.json();
  } catch (error) {
  }

  // 401 con token: la sesion vencio, se vuelve al login
  if (respuesta.status === 401 && token) {
    cerrarSesion("La sesión venció. Inicie sesión otra vez.");
  }

  if (!respuesta.ok) {
    let texto = "Error " + respuesta.status;
    if (datos && datos.detail) {
      texto = typeof datos.detail === "string" ? datos.detail : JSON.stringify(datos.detail);
    }
    if (datos && Array.isArray(datos.errores)) {
      texto += ": " + datos.errores.map(e => e.campo + " - " + e.mensaje).join("; ");
    }
    const fallo = new Error(texto);
    fallo.status = respuesta.status;
    throw fallo;
  }
  return datos;
}

function servicioCaido(error) {
  return error.status === 0 || error.status === 502 || error.status === 503 || error.status === 504;
}

// igual que llamarApi pero devuelve null si falla, para que inicio cargue lo demas
async function intentarApi(metodo, ruta) {
  try {
    return await llamarApi(metodo, ruta);
  } catch (error) {
    return null;
  }
}

// color de la etiqueta segun el estado
const CLASE_ESTADO = {
  Activo: "ok", Inactivo: "neutro",
  Pendiente: "aviso", Aprobada: "ok", Rechazada: "critico", Cancelada: "neutro",
  Activa: "critico", Atendida: "aviso", Resuelta: "ok"
};

function pildora(texto, clase) {
  return `<span class="estado ${clase || CLASE_ESTADO[texto] || "neutro"}">${escapar(texto)}</span>`;
}

function situacionExistencia(cantidad, minimo) {
  if (cantidad === 0) {
    return { texto: "Sin unidades", color: "rojo", clase: "critico", tarjeta: "vacio" };
  }
  if (cantidad < minimo) {
    return { texto: "Bajo el mínimo", color: "ambar", clase: "aviso", tarjeta: "bajo" };
  }
  return { texto: "Normal", color: "verde", clase: "ok", tarjeta: "" };
}

function barraNivel(cantidad, minimo) {
  const escala = Math.max(minimo * 2, cantidad, 1);
  const ancho = Math.max(2, Math.round(cantidad / escala * 100));
  const marca = Math.round(minimo / escala * 100);
  const color = situacionExistencia(cantidad, minimo).color;
  return `
    <div class="barra" title="${cantidad} de ${minimo} unidades mínimas">
      <div class="barra-relleno ${color}" style="width: ${ancho}%"></div>
      <span class="barra-minimo" style="left: ${marca}%"></span>
    </div>`;
}

function bloqueSinDatos(titulo, texto, reintentar) {
  const boton = reintentar
    ? `<button class="secundario pequeno" onclick="${reintentar}">Reintentar</button>`
    : "";
  return `
    <div class="sin-datos ${reintentar ? "caido" : ""}">
      <b>${escapar(titulo)}</b>
      <span>${escapar(texto)}</span>
      ${boton}
    </div>`;
}

function textoCargando(texto) {
  return `<p class="nota relleno">${escapar(texto)}</p>`;
}

function bloqueServicioCaido(nombre, reintentar) {
  return bloqueSinDatos(
    "El servicio de " + nombre + " no responde",
    "No se pudieron cargar los datos. Las demás secciones siguen funcionando.",
    reintentar
  );
}

function mostrar(id, visible) {
  document.getElementById(id).hidden = !visible;
}

function irAlPanel(id) {
  document.getElementById(id).scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function mostrarMensaje(idCaja, texto, tipo) {
  const caja = document.getElementById(idCaja);
  caja.textContent = texto;
  caja.className = "mensaje " + tipo;
  caja.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function ocultarMensaje(idCaja) {
  document.getElementById(idCaja).className = "mensaje";
}

function leerFormulario(formulario) {
  const datos = {};
  new FormData(formulario).forEach((valor, campo) => {
    if (valor !== "") {
      datos[campo] = valor;
    }
  });
  return datos;
}

function armarConsulta(filtros) {
  const parametros = new URLSearchParams();
  for (const campo in filtros) {
    if (filtros[campo] !== "" && filtros[campo] !== undefined && filtros[campo] !== null) {
      parametros.append(campo, filtros[campo]);
    }
  }
  const texto = parametros.toString();
  return texto ? "?" + texto : "";
}

// para no meter html de los datos en la pagina
function escapar(valor) {
  if (valor === null || valor === undefined) {
    return "";
  }
  return String(valor)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatearFechaHora(valor) {
  if (!valor) {
    return "";
  }
  return String(valor).replace("T", " ").slice(0, 16);
}

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

function fechaCorta(valor) {
  if (!valor) {
    return "";
  }
  const texto = String(valor);
  const mes = MESES[Number(texto.slice(5, 7)) - 1];
  const dia = Number(texto.slice(8, 10));
  const hora = texto.slice(11, 16);
  return dia + " " + mes + (hora ? ", " + hora : "");
}

function fechaDeHoy() {
  const hoy = new Date();
  const mes = String(hoy.getMonth() + 1).padStart(2, "0");
  const dia = String(hoy.getDate()).padStart(2, "0");
  return hoy.getFullYear() + "-" + mes + "-" + dia;
}

function llenarSelectsDeTipos() {
  document.querySelectorAll("select[data-tipos]").forEach(select => {
    if (select.dataset.tipos === "todos") {
      select.add(new Option("Todos", ""));
    }
    TIPOS_SANGUINEOS.forEach(tipo => select.add(new Option(tipo, tipo)));
  });
}
