// Inicio y cierre de sesion. El token se guarda en sessionStorage,
// asi se borra al cerrar la pestaña.

async function iniciarSesion(evento) {
  evento.preventDefault();
  const boton = document.getElementById("boton-entrar");
  boton.disabled = true;
  try {
    const datos = await llamarApi("POST", "/usuarios/login", leerFormulario(evento.target));
    sessionStorage.setItem("token", datos.access_token);
    sessionStorage.setItem("rol", datos.rol);
    sessionStorage.setItem("nombre", datos.nombre);
    sessionStorage.setItem("usuario", datos.usuario);
    evento.target.reset();
    ocultarMensaje("msg-login");
    entrar();
  } catch (error) {
    mostrarMensaje("msg-login", error.message, "error");
  } finally {
    boton.disabled = false;
  }
}

function cerrarSesion(mensaje) {
  sessionStorage.clear();
  document.body.dataset.rol = "";
  mostrar("app", false);
  mostrar("pantalla-login", true);
  if (mensaje) {
    mostrarMensaje("msg-login", mensaje, "error");
  }
}

// muestra la aplicacion con el menu del rol de la sesion
function entrar() {
  document.body.dataset.rol = sessionStorage.getItem("rol");
  document.getElementById("sesion-nombre").textContent = sessionStorage.getItem("nombre");
  document.getElementById("sesion-usuario").textContent = "Usuario: " + sessionStorage.getItem("usuario");
  mostrar("pantalla-login", false);
  mostrar("app", true);
  mostrarSeccion("inicio");
}

function rolActual() {
  return sessionStorage.getItem("rol");
}
