// Inicio y cierre de sesion. Igual que el frontend Flask visto en clase: primero
// /api/auth/login devuelve el token y despues /api/auth/me lo comprueba y dice
// los roles. El token se guarda en sessionStorage, asi se borra al cerrar la pestaña.

const NOMBRE_ROL = {
  registro: "Personal de registro",
  admin: "Administrador",
  solicitante: "Personal solicitante"
};

async function iniciarSesion(evento) {
  evento.preventDefault();
  const boton = document.getElementById("boton-entrar");
  boton.disabled = true;
  try {
    const datos = await llamarApi("POST", "/api/auth/login", leerFormulario(evento.target));
    sessionStorage.setItem("token", datos.access_token);
    const usuario = await llamarApi("GET", "/api/auth/me");
    // los roles vienen en mayuscula (ADMIN); el menu usa minuscula (admin)
    sessionStorage.setItem("rol", usuario.roles[0].toLowerCase());
    sessionStorage.setItem("usuario", usuario.username);
    evento.target.reset();
    ocultarMensaje("msg-login");
    entrar();
  } catch (error) {
    sessionStorage.clear();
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
  const rol = rolActual();
  document.body.dataset.rol = rol;
  document.getElementById("sesion-nombre").textContent = NOMBRE_ROL[rol] || rol;
  document.getElementById("sesion-usuario").textContent = "Usuario: " + sessionStorage.getItem("usuario");
  mostrar("pantalla-login", false);
  mostrar("app", true);
  mostrarSeccion("inicio");
}

function rolActual() {
  return sessionStorage.getItem("rol");
}
