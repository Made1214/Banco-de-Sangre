// Funciones comunes que usan todas las secciones de la web.
// La web nunca habla directo con un microservicio: todas las
// peticiones van al API Gateway (misma dirección de la página),
// que las reenvía al servicio que corresponde.

const TIPOS_SANGUINEOS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];


// Hace una petición a la API y devuelve el JSON de la respuesta.
// Si la API responde con error, lanza una excepción con el mensaje
// en español que manda el servicio (campo "detail" y lista "errores").
async function llamarApi(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: {} };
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
    // la respuesta no trae JSON
  }

  if (!respuesta.ok) {
    let texto = "Error " + respuesta.status;
    if (datos && datos.detail) {
      texto = typeof datos.detail === "string" ? datos.detail : JSON.stringify(datos.detail);
    }
    // Errores de validación: {"detail": "Datos inválidos", "errores": [{campo, mensaje}]}
    if (datos && Array.isArray(datos.errores)) {
      texto += ": " + datos.errores.map(e => e.campo + " - " + e.mensaje).join("; ");
    }
    const fallo = new Error(texto);
    fallo.status = respuesta.status;       // para saber si el servicio está caído
    throw fallo;
  }
  return datos;
}


// El gateway responde 503 cuando el contenedor del servicio está detenido
function servicioCaido(error) {
  return error.status === 0 || error.status === 502 || error.status === 503 || error.status === 504;
}

// Igual que llamarApi, pero si falla devuelve null en lugar de lanzar el error.
// Se usa en Inicio, donde un servicio caído no debe impedir mostrar lo demás.
async function intentarApi(metodo, ruta) {
  try {
    return await llamarApi(metodo, ruta);
  } catch (error) {
    return null;
  }
}


// Píldora de estado: color de fondo y texto, así no depende solo del color
const CLASE_ESTADO = {
  Activo: "ok", Inactivo: "neutro",
  Pendiente: "aviso", Aprobada: "ok", Rechazada: "critico", Cancelada: "neutro",
  Activa: "critico", Atendida: "aviso", Resuelta: "ok"
};

function pildora(texto, clase) {
  return `<span class="estado ${clase || CLASE_ESTADO[texto] || "neutro"}">${escapar(texto)}</span>`;
}


// Situación de un tipo sanguíneo según su nivel mínimo:
// sin unidades (rojo), bajo el mínimo (ámbar) o normal (verde)
function situacionExistencia(cantidad, minimo) {
  if (cantidad === 0) {
    return { texto: "Sin unidades", color: "rojo", clase: "critico", tarjeta: "vacio" };
  }
  if (cantidad < minimo) {
    return { texto: "Bajo el mínimo", color: "ambar", clase: "aviso", tarjeta: "bajo" };
  }
  return { texto: "Normal", color: "verde", clase: "ok", tarjeta: "" };
}

// Barra de nivel. La escala va hasta el doble del mínimo (o hasta la
// cantidad, si es mayor) y la rayita marca dónde está el mínimo.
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


// Recuadro para cuando no hay datos o el servicio no responde.
// "reintentar" es el texto de la función que se llama con el botón.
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

// Texto mientras llega la respuesta. Con un servicio detenido el gateway
// tarda unos segundos en responder 503, y así la pantalla no se ve vacía.
function textoCargando(texto) {
  return `<p class="nota relleno">${escapar(texto)}</p>`;
}

// Mensaje estándar cuando un servicio está detenido
function bloqueServicioCaido(nombre, reintentar) {
  return bloqueSinDatos(
    "El servicio de " + nombre + " no responde",
    "No se pudieron cargar los datos. Las demás secciones siguen funcionando.",
    reintentar
  );
}


// Muestra u oculta un elemento con el atributo hidden
function mostrar(id, visible) {
  document.getElementById(id).hidden = !visible;
}

// En pantallas angostas el panel de la derecha queda debajo de la tabla;
// al abrirlo se baja hasta él para que se vea
function irAlPanel(id) {
  document.getElementById(id).scrollIntoView({ behavior: "smooth", block: "nearest" });
}


// Muestra un mensaje verde (exito) o rojo (error) en la caja indicada
function mostrarMensaje(idCaja, texto, tipo) {
  const caja = document.getElementById(idCaja);
  caja.textContent = texto;
  caja.className = "mensaje " + tipo;
  caja.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function ocultarMensaje(idCaja) {
  document.getElementById(idCaja).className = "mensaje";
}


// Lee un formulario y devuelve un objeto {campo: valor}.
// Los campos vacíos no se incluyen, así la API usa su valor por defecto.
function leerFormulario(formulario) {
  const datos = {};
  new FormData(formulario).forEach((valor, campo) => {
    if (valor !== "") {
      datos[campo] = valor;
    }
  });
  return datos;
}


// Arma la parte "?a=1&b=2" de una URL con los filtros que tengan valor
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


// Evita que un texto escrito por el usuario se interprete como HTML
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


// "2026-12-02T23:47:13.720375-05:00"  ->  "2026-12-02 23:47"
// La API ya devuelve la hora de Panamá, solo se recorta el texto.
function formatearFechaHora(valor) {
  if (!valor) {
    return "";
  }
  return String(valor).replace("T", " ").slice(0, 16);
}


// "2026-12-02T23:47:13-05:00"  ->  "2 dic, 23:47" (para listas cortas)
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


// Fecha de hoy en formato AAAA-MM-DD (hora local del navegador)
function fechaDeHoy() {
  const hoy = new Date();
  const mes = String(hoy.getMonth() + 1).padStart(2, "0");
  const dia = String(hoy.getDate()).padStart(2, "0");
  return hoy.getFullYear() + "-" + mes + "-" + dia;
}


// Llena todos los <select data-tipos> con los 8 tipos sanguíneos.
// Si el select tiene data-tipos="todos", agrega primero la opción "Todos".
function llenarSelectsDeTipos() {
  document.querySelectorAll("select[data-tipos]").forEach(select => {
    if (select.dataset.tipos === "todos") {
      select.add(new Option("Todos", ""));
    }
    TIPOS_SANGUINEOS.forEach(tipo => select.add(new Option(tipo, tipo)));
  });
}
