import hashlib, math, re, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="API Segunda Página v1.0", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
DB_NAME = "segunda_pagina.db"
hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

@app.get("/")
def servir_frontend():
    return FileResponse(BASE_DIR / "index4.html")

app = FastAPI(title="API Segunda Página v1.0", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
DB_NAME = "segunda_pagina.db"
hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS Usuario (id_usuario INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, correo TEXT UNIQUE NOT NULL, contrasena_hash TEXT NOT NULL, tipo_usuario TEXT NOT NULL, reputacion_promedio REAL DEFAULT 5.0, inasistencias INTEGER DEFAULT 0, cuenta_bloqueada INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS Institucion (id_institucion INTEGER PRIMARY KEY, nombre_oficial TEXT NOT NULL, clave_cct_registro TEXT UNIQUE NOT NULL, direccion_fisica TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS Libro (id_libro INTEGER PRIMARY KEY AUTOINCREMENT, isbn TEXT NOT NULL, titulo TEXT NOT NULL, autor TEXT NOT NULL, materia_genero TEXT NOT NULL, estado_fisico TEXT NOT NULL, tipo_transaccion TEXT NOT NULL, disponibilidad INTEGER DEFAULT 1, latitud REAL NOT NULL, longitud REAL NOT NULL, id_propietario INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS Transaccion (id_transaccion INTEGER PRIMARY KEY AUTOINCREMENT, id_libro_solicitado INTEGER NOT NULL, id_libro_ofrecido INTEGER, id_solicitante INTEGER NOT NULL, estatus TEXT DEFAULT 'Pendiente', codigo_qr TEXT, fecha_solicitud TEXT DEFAULT CURRENT_TIMESTAMP, fecha_entrega TEXT);
        CREATE TABLE IF NOT EXISTS NecesidadInstitucional (id_necesidad INTEGER PRIMARY KEY AUTOINCREMENT, id_institucion INTEGER NOT NULL, titulo_requerido TEXT NOT NULL, materia_genero TEXT NOT NULL, cantidad_requerida INTEGER NOT NULL, estatus_necesidad TEXT DEFAULT 'Activa');
        CREATE TABLE IF NOT EXISTS Alerta (id_alerta INTEGER PRIMARY KEY AUTOINCREMENT, id_usuario INTEGER NOT NULL, criterio_titulo_isbn TEXT NOT NULL, radio_km REAL DEFAULT 5.0, activa INTEGER DEFAULT 1);
        CREATE TABLE IF NOT EXISTS Calificacion (id_calificacion INTEGER PRIMARY KEY AUTOINCREMENT, id_transaccion INTEGER NOT NULL, id_emisor INTEGER NOT NULL, id_receptor INTEGER NOT NULL, puntuacion INTEGER NOT NULL, comentario TEXT);
        """)
        if conn.execute("SELECT COUNT(*) FROM Usuario").fetchone()[0] == 0:
            conn.executemany("INSERT INTO Usuario VALUES (?,?,?,?,?,?,?,?)", [
                (101, 'Stephany Ramírez', 'stephany.ramirez@comunidad.edu.mx', hash_pw('hash123'), 'Estudiante', 4.9, 0, 0),
                (102, 'Ana Gómez', 'ana.gomez@comunidad.edu.mx', hash_pw('hash123'), 'Estudiante', 5.0, 0, 0),
                (103, 'Biblioteca Central UAC', 'biblioteca@comunidad.edu.mx', hash_pw('hash123'), 'Institucion', 5.0, 0, 0)
            ])
            conn.execute("INSERT INTO Institucion VALUES (103, 'Biblioteca Universidad Cuauhtémoc', '14PSU0045K', 'Av. del Bajío 5901, Zapopan, Jal.')")
            conn.executemany("INSERT INTO Libro VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                (501, '978-607-31-0174-8', 'Ingeniería de Software', 'Ian Sommerville', 'Ingeniería / Sistemas', 'Excelente', 'Intercambio', 1, 20.6767, -103.3475, 101),
                (508, '978-844-81-5642-8', 'Redes de Computadoras', 'Andrew Tanenbaum', 'Redes / Telemática', 'Bueno', 'Intercambio', 1, 20.6780, -103.3490, 102),
                (509, '978-607-15-0322-0', 'Cálculo de una Variable', 'James Stewart', 'Matemáticas', 'Bueno', 'Donacion', 1, 20.6750, -103.3460, 101)
            ])
            conn.execute("INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida) VALUES (103, 'Fundamentos de Bases de Datos', 'Ingeniería / Sistemas', 5)")

init_db()

# ================= MODELOS PYDANTIC =================
class UsuarioCreate(BaseModel):
    nombre: str; correo: str; contrasena: str; tipo_usuario: str = "Estudiante"
    nombre_oficial: Optional[str] = None; clave_cct_registro: Optional[str] = None; direccion_fisica: Optional[str] = None

class UsuarioLogin(BaseModel):
    correo: str; contrasena: str

class LibroCreate(BaseModel):
    isbn: str; titulo: str; autor: str; materia_genero: str; estado_fisico: str; tipo_transaccion: str
    latitud: float = Field(..., ge=-90, le=90); longitud: float = Field(..., ge=-180, le=180); id_propietario: int

class TransaccionCreate(BaseModel):
    id_libro_solicitado: int; id_libro_ofrecido: Optional[int] = None; id_solicitante: int

class NecesidadCreate(BaseModel):
    id_institucion: int; titulo_requerido: str; materia_genero: str; cantidad_requerida: int

class AlertaCreate(BaseModel):
    id_usuario: int; criterio_titulo_isbn: str; radio_km: float = 5.0

class CalificacionCreate(BaseModel):
    id_transaccion: int; id_emisor: int; id_receptor: int; puntuacion: int = Field(..., ge=1, le=5); comentario: str

# ================= SERVICIO GEOLOCALIZACIÓN (Haversine) =================
def calcular_proximidad_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    return round(6371.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

# ================= GESTOR USUARIOS, LOGIN & REPUTACIÓN =================
@app.post("/api/usuarios/registro")
def registrar_usuario(u: UsuarioCreate):
    if not re.match(r"^[\w\.-]+@([\w-]+\.)+(edu\.mx|edu)$", u.correo.strip()):
        raise HTTPException(400, "Debe usar un correo institucional válido (.edu.mx / .edu)")
    try:
        with get_db() as conn:
            uid = conn.execute("INSERT INTO Usuario (nombre, correo, contrasena_hash, tipo_usuario) VALUES (?,?,?,?)",
                               (u.nombre.strip(), u.correo.strip().lower(), hash_pw(u.contrasena), u.tipo_usuario)).lastrowid
            if u.tipo_usuario == "Institucion":
                conn.execute("INSERT INTO Institucion VALUES (?,?,?,?)",
                             (uid, u.nombre_oficial or u.nombre, u.clave_cct_registro or f"CCT-{uid}", u.direccion_fisica or "Sin dirección"))
            user = dict(conn.execute("SELECT id_usuario, nombre, correo, tipo_usuario, reputacion_promedio, inasistencias, cuenta_bloqueada FROM Usuario WHERE id_usuario = ?", (uid,)).fetchone())
            return {"mensaje": "Usuario registrado", "usuario": user}
    except sqlite3.IntegrityError:
        raise HTTPException(400, "El correo o clave CCT ya está registrado")

@app.post("/api/usuarios/login")
def iniciar_sesion(cred: UsuarioLogin):
    with get_db() as conn:
        user = conn.execute(
            "SELECT id_usuario, nombre, correo, tipo_usuario, reputacion_promedio, inasistencias, cuenta_bloqueada FROM Usuario WHERE correo = ? AND contrasena_hash = ?",
            (cred.correo.strip().lower(), hash_pw(cred.contrasena))
        ).fetchone()
    if not user:
        raise HTTPException(401, "Correo institucional o contraseña incorrectos")
    return {"mensaje": "Sesión iniciada", "usuario": dict(user)}

@app.get("/api/usuarios")
def listar_usuarios():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT id_usuario, nombre, correo, tipo_usuario, reputacion_promedio, inasistencias, cuenta_bloqueada FROM Usuario").fetchall()]

# ================= GESTOR CATÁLOGO & INVENTARIO =================
@app.get("/api/isbn/{isbn}")
async def consultar_isbn_externo(isbn: str):
    clean = isbn.replace("-", "").strip()
    async with httpx.AsyncClient() as client:
        data = (await client.get(f"https://openlibrary.org/api/books?bibkeys=ISBN:{clean}&format=json&jscmd=data", timeout=5.0)).json()
    if info := data.get(f"ISBN:{clean}"):
        return {
            "encontrado": True, "titulo": info.get("title", ""),
            "autor": ", ".join(a["name"] for a in info.get("authors", [])) or "Autor Desconocido",
            "materia_genero": info.get("subjects", [{"name": "General"}])[0]["name"]
        }
    return {"encontrado": False, "mensaje": "ISBN no encontrado en OpenLibrary; ingrese manualmente."}

@app.post("/api/libros")
def publicar_libro(l: LibroCreate):
    with get_db() as conn:
        libro_id = conn.execute(
            "INSERT INTO Libro (isbn, titulo, autor, materia_genero, estado_fisico, tipo_transaccion, disponibilidad, latitud, longitud, id_propietario) VALUES (?,?,?,?,?,?,1,?,?,?)",
            (l.isbn, l.titulo, l.autor, l.materia_genero, l.estado_fisico, l.tipo_transaccion, l.latitud, l.longitud, l.id_propietario)
        ).lastrowid
        notifs = [f"Alerta #{a['id_alerta']} activada para usuario {a['id_usuario']}"
                  for a in conn.execute("SELECT * FROM Alerta WHERE activa = 1").fetchall()
                  if a["criterio_titulo_isbn"].lower() in l.titulo.lower() or a["criterio_titulo_isbn"] == l.isbn]
        return {"mensaje": "Libro publicado exitosamente", "id_libro": libro_id, "alertas_disparadas": notifs}

@app.get("/api/libros")
def buscar_libros(q: str = "", lat: float = 20.6767, lon: float = -103.3475, radio_km: float = 50.0, solo_disponibles: bool = True):
    with get_db() as conn:
        rows = conn.execute("SELECT l.*, u.nombre as propietario_nombre, u.reputacion_promedio FROM Libro l JOIN Usuario u ON l.id_propietario = u.id_usuario").fetchall()
    resultados = []
    for r in rows:
        item = dict(r)
        if solo_disponibles and not item["disponibilidad"]:
            continue
        item["distancia_km"] = calcular_proximidad_km(lat, lon, item["latitud"], item["longitud"])
        if item["distancia_km"] <= radio_km and any(q.lower() in str(item[k]).lower() for k in ("titulo", "autor", "materia_genero", "isbn")):
            resultados.append(item)
    return sorted(resultados, key=lambda x: x["distancia_km"])

@app.post("/api/necesidades")
def publicar_necesidad(n: NecesidadCreate):
    with get_db() as conn:
        user = conn.execute("SELECT tipo_usuario FROM Usuario WHERE id_usuario = ?", (n.id_institucion,)).fetchone()
        if not user or user["tipo_usuario"] != "Institucion":
            raise HTTPException(403, "Acceso denegado: Se requiere cuenta institucional verificada (CU_03)")
        conn.execute("INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida) VALUES (?,?,?,?)",
                     (n.id_institucion, n.titulo_requerido, n.materia_genero, n.cantidad_requerida))
    return {"mensaje": "Necesidad institucional publicada"}

@app.get("/api/necesidades")
def listar_necesidades():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("SELECT n.*, i.nombre_oficial, i.clave_cct_registro FROM NecesidadInstitucional n JOIN Institucion i ON n.id_institucion = i.id_institucion").fetchall()]

@app.post("/api/alertas")
def crear_alerta(a: AlertaCreate):
    with get_db() as conn:
        conn.execute("INSERT INTO Alerta (id_usuario, criterio_titulo_isbn, radio_km) VALUES (?,?,?)", (a.id_usuario, a.criterio_titulo_isbn, a.radio_km))
    return {"mensaje": "Alerta configurada"}

# ================= GESTOR TRANSACCIONES =================
@app.post("/api/transacciones")
def solicitar_transaccion(tx: TransaccionCreate):
    with get_db() as conn:
        sol = conn.execute("SELECT * FROM Usuario WHERE id_usuario = ?", (tx.id_solicitante,)).fetchone()
        if not sol or sol["cuenta_bloqueada"] or sol["inasistencias"] >= 3:
            raise HTTPException(403, "Cuenta bloqueada por acumular 3 o más inasistencias.")
        libro = conn.execute("SELECT * FROM Libro WHERE id_libro = ?", (tx.id_libro_solicitado,)).fetchone()
        if not libro or not libro["disponibilidad"]:
            raise HTTPException(409, "El ejemplar ya no está disponible o está en Proceso de Entrega.")
        if libro["id_propietario"] == tx.id_solicitante:
            raise HTTPException(400, "No puedes solicitar tu propio libro.")
        tx_id = conn.execute("INSERT INTO Transaccion (id_libro_solicitado, id_libro_ofrecido, id_solicitante, estatus) VALUES (?,?,?,'Pendiente')",
                             (tx.id_libro_solicitado, tx.id_libro_ofrecido, tx.id_solicitante)).lastrowid
        conn.execute("UPDATE Libro SET disponibilidad = 0 WHERE id_libro = ?", (tx.id_libro_solicitado,))
        return {"mensaje": "Solicitud creada en estado Pendiente", "id_transaccion": tx_id}

@app.get("/api/transacciones")
def listar_transacciones():
    with get_db() as conn:
        return [dict(r) for r in conn.execute("""
            SELECT t.*, l.titulo as libro_titulo, l.tipo_transaccion, l.id_propietario,
                   u_sol.nombre as solicitante_nombre, u_prop.nombre as propietario_nombre
            FROM Transaccion t
            JOIN Libro l ON t.id_libro_solicitado = l.id_libro
            JOIN Usuario u_sol ON t.id_solicitante = u_sol.id_usuario
            JOIN Usuario u_prop ON l.id_propietario = u_prop.id_usuario
            ORDER BY t.id_transaccion DESC
        """).fetchall()]

@app.put("/api/transacciones/{id_tx}/aceptar")
def aceptar_solicitud(id_tx: int):
    qr = f"SP-QR-{id_tx}-{uuid.uuid4().hex[:6].upper()}"
    with get_db() as conn:
        conn.execute("UPDATE Transaccion SET estatus = 'Aceptado', codigo_qr = ? WHERE id_transaccion = ?", (qr, id_tx))
    return {"mensaje": "Solicitud aceptada", "codigo_qr": qr}

@app.put("/api/transacciones/{id_tx}/confirmar-entrega")
def confirmar_entrega(id_tx: int):
    with get_db() as conn:
        conn.execute("UPDATE Transaccion SET estatus = 'Concretado', fecha_entrega = ? WHERE id_transaccion = ?",
                     (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), id_tx))
    return {"mensaje": "Entrega confirmada vía QR. Calificación mutua habilitada."}

def _cancelar_y_restaurar(conn, id_tx: int):
    if tx := conn.execute("SELECT id_libro_solicitado FROM Transaccion WHERE id_transaccion = ?", (id_tx,)).fetchone():
        conn.execute("UPDATE Libro SET disponibilidad = 1 WHERE id_libro = ?", (tx["id_libro_solicitado"],))
    conn.execute("UPDATE Transaccion SET estatus = 'Cancelado' WHERE id_transaccion = ?", (id_tx,))

@app.put("/api/transacciones/{id_tx}/cancelar")
def rechazar_o_cancelar(id_tx: int):
    with get_db() as conn:
        _cancelar_y_restaurar(conn, id_tx)
    return {"mensaje": "Transacción cancelada y disponibilidad restaurada"}

@app.put("/api/transacciones/{id_tx}/inasistencia")
def reportar_inasistencia(id_tx: int, id_usuario_infractor: int):
    with get_db() as conn:
        _cancelar_y_restaurar(conn, id_tx)
        conn.execute("UPDATE Usuario SET inasistencias = inasistencias + 1 WHERE id_usuario = ?", (id_usuario_infractor,))
        conn.execute("UPDATE Usuario SET cuenta_bloqueada = 1 WHERE id_usuario = ? AND inasistencias >= 3", (id_usuario_infractor,))
    return {"mensaje": "Inasistencia registrada y disponibilidad restaurada"}

# ================= CALIFICACIONES & IMPACTO ODS 12 =================
@app.post("/api/calificaciones")
def calificar_usuario(c: CalificacionCreate):
    with get_db() as conn:
        tx = conn.execute("SELECT estatus FROM Transaccion WHERE id_transaccion = ?", (c.id_transaccion,)).fetchone()
        if not tx or tx["estatus"] != "Concretado":
            raise HTTPException(400, "Solo se pueden calificar transacciones en estado 'Concretado'")
        conn.execute("INSERT INTO Calificacion (id_transaccion, id_emisor, id_receptor, puntuacion, comentario) VALUES (?,?,?,?,?)",
                     (c.id_transaccion, c.id_emisor, c.id_receptor, c.puntuacion, c.comentario))
        avg = conn.execute("SELECT AVG(puntuacion) FROM Calificacion WHERE id_receptor = ?", (c.id_receptor,)).fetchone()[0]
        conn.execute("UPDATE Usuario SET reputacion_promedio = ? WHERE id_usuario = ?", (round(avg, 2), c.id_receptor))
    return {"mensaje": "Calificación registrada y reputación actualizada"}

@app.get("/api/impacto")
def metricas_impacto():
    with get_db() as conn:
        libros = conn.execute("SELECT COUNT(*) FROM Libro").fetchone()[0]
        concretados = conn.execute("SELECT COUNT(*) FROM Transaccion WHERE estatus = 'Concretado'").fetchone()[0]
    return {"libros_registrados": libros, "intercambios_concretados": concretados,
            "kg_residuos_evitados": round((libros + concretados) * 0.65, 2), "ahorro_estimado_mxn": concretados * 450}

@app.get("/")
def servir_frontend():
    return FileResponse("index.html")