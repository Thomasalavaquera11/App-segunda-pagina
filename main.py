import hashlib, math, re, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
DB_NAME = str(BASE_DIR / "segunda_pagina.db")
hash_pw = lambda p: hashlib.sha256(p.encode()).hexdigest()

app = FastAPI(title="API Segunda Página v1.0", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==================== BASE DE DATOS ====================
@contextmanager
def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS Usuario (
            id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre VARCHAR(100) NOT NULL,
            correo VARCHAR(150) UNIQUE NOT NULL,
            contrasena_hash VARCHAR(255) NOT NULL,
            tipo_usuario VARCHAR(20) CHECK(tipo_usuario IN ('Estudiante', 'Institucion')) NOT NULL,
            reputacion_promedio FLOAT DEFAULT 5.0,
            inasistencias INTEGER DEFAULT 0,
            cuenta_bloqueada BOOLEAN DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS Institucion (
            id_institucion INTEGER PRIMARY KEY,
            nombre_oficial VARCHAR(150) NOT NULL,
            clave_cct_registro VARCHAR(50) UNIQUE NOT NULL,
            direccion_fisica VARCHAR(255) NOT NULL,
            FOREIGN KEY (id_institucion) REFERENCES Usuario(id_usuario)
        );

        CREATE TABLE IF NOT EXISTS Libro (
            id_libro INTEGER PRIMARY KEY AUTOINCREMENT,
            isbn VARCHAR(20) NOT NULL,
            titulo VARCHAR(200) NOT NULL,
            autor VARCHAR(150) NOT NULL,
            materia_genero VARCHAR(100) NOT NULL,
            estado_fisico VARCHAR(50) NOT NULL,
            tipo_transaccion VARCHAR(20) CHECK(tipo_transaccion IN ('Donacion', 'Intercambio')) NOT NULL,
            disponibilidad BOOLEAN DEFAULT 1,
            latitud FLOAT NOT NULL CHECK(latitud BETWEEN -90 AND 90),
            longitud FLOAT NOT NULL CHECK(longitud BETWEEN -180 AND 180),
            id_propietario INTEGER NOT NULL,
            FOREIGN KEY (id_propietario) REFERENCES Usuario(id_usuario)
        );

        CREATE TABLE IF NOT EXISTS Transaccion (
            id_transaccion INTEGER PRIMARY KEY AUTOINCREMENT,
            id_libro_solicitado INTEGER NOT NULL,
            id_libro_ofrecido INTEGER NULL,
            id_solicitante INTEGER NOT NULL,
            estatus VARCHAR(20) CHECK(estatus IN ('Pendiente', 'Aceptado', 'Concretado', 'Cancelado')) DEFAULT 'Pendiente',
            codigo_qr VARCHAR(64) NULL,
            fecha_solicitud TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            fecha_entrega TIMESTAMP NULL,
            FOREIGN KEY (id_libro_solicitado) REFERENCES Libro(id_libro),
            FOREIGN KEY (id_libro_ofrecido) REFERENCES Libro(id_libro),
            FOREIGN KEY (id_solicitante) REFERENCES Usuario(id_usuario)
        );

        CREATE TABLE IF NOT EXISTS NecesidadInstitucional (
            id_necesidad INTEGER PRIMARY KEY AUTOINCREMENT,
            id_institucion INTEGER NOT NULL,
            titulo_requerido VARCHAR(200) NOT NULL,
            materia_genero VARCHAR(100) NOT NULL,
            cantidad_requerida INTEGER NOT NULL,
            estatus_necesidad VARCHAR(20) CHECK(estatus_necesidad IN ('Activa', 'Cubierta')) DEFAULT 'Activa',
            FOREIGN KEY (id_institucion) REFERENCES Institucion(id_institucion)
        );

        CREATE TABLE IF NOT EXISTS Alerta (
            id_alerta INTEGER PRIMARY KEY AUTOINCREMENT,
            id_usuario INTEGER NOT NULL,
            criterio_titulo_isbn VARCHAR(150) NOT NULL,
            radio_km FLOAT DEFAULT 5.0,
            activa BOOLEAN DEFAULT 1,
            FOREIGN KEY (id_usuario) REFERENCES Usuario(id_usuario)
        );

        CREATE TABLE IF NOT EXISTS Calificacion (
            id_calificacion INTEGER PRIMARY KEY AUTOINCREMENT,
            id_transaccion INTEGER NOT NULL,
            id_emisor INTEGER NOT NULL,
            id_receptor INTEGER NOT NULL,
            puntuacion INTEGER CHECK(puntuacion BETWEEN 1 AND 5) NOT NULL,
            comentario TEXT,
            FOREIGN KEY (id_transaccion) REFERENCES Transaccion(id_transaccion),
            FOREIGN KEY (id_emisor) REFERENCES Usuario(id_usuario),
            FOREIGN KEY (id_receptor) REFERENCES Usuario(id_usuario)
        );
        """)

        if conn.execute("SELECT COUNT(*) FROM Usuario").fetchone()[0] == 0:
            pw = hash_pw("hash123")
            conn.executemany(
                "INSERT INTO Usuario (id_usuario, nombre, correo, contrasena_hash, tipo_usuario, reputacion_promedio) VALUES (?,?,?,?,?,?)",
                [
                    (101, "Stephany Ramírez", "stephany.ramirez@comunidad.edu.mx", pw, "Estudiante", 4.9),
                    (102, "Ana Gómez", "ana.gomez@comunidad.edu.mx", pw, "Estudiante", 5.0),
                    (103, "Biblioteca Central UAC", "biblioteca@comunidad.edu.mx", pw, "Institucion", 5.0),
                ],
            )
            conn.execute(
                "INSERT INTO Institucion VALUES (103, 'Biblioteca Universidad Cuauhtémoc', '14PSU0045K', 'Av. Hidalgo 1405, Guadalajara')"
            )
            conn.executemany(
                "INSERT INTO Libro (id_libro, isbn, titulo, autor, materia_genero, estado_fisico, tipo_transaccion, latitud, longitud, id_propietario) VALUES (?,?,?,?,?,?,?,?,?,?)",
                [
                    (501, "978-607-31-0174-8", "Ingeniería de Software", "Ian Sommerville", "Ingeniería / Sistemas", "Excelente", "Intercambio", 20.6767, -103.3475, 101),
                    (508, "978-844-81-5642-8", "Redes de Computadoras", "Andrew Tanenbaum", "Redes / Telemática", "Bueno", "Intercambio", 20.6780, -103.3490, 102),
                    (509, "978-607-15-0322-0", "Cálculo de una Variable", "James Stewart", "Matemáticas", "Bueno", "Donacion", 20.6750, -103.3460, 101),
                ],
            )
            conn.execute(
                "INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida) VALUES (103, 'Fundamentos de Bases de Datos', 'Ingeniería / Sistemas', 5)"
            )


init_db()


# ==================== ESQUEMAS PYDANTIC ====================
class LoginReq(BaseModel):
    correo: str
    contrasena: str


class RegistroReq(BaseModel):
    nombre: str
    correo: str
    contrasena: str
    tipo_usuario: str
    clave_cct_registro: Optional[str] = None
    direccion_fisica: Optional[str] = None


class LibroCreate(BaseModel):
    isbn: str
    titulo: str
    autor: str
    materia_genero: str
    estado_fisico: str
    tipo_transaccion: str
    latitud: float = Field(..., ge=-90, le=90)
    longitud: float = Field(..., ge=-180, le=180)
    id_propietario: int


class TransaccionCreate(BaseModel):
    id_libro_solicitado: int
    id_libro_ofrecido: Optional[int] = None
    id_solicitante: int


class NecesidadCreate(BaseModel):
    id_institucion: int
    titulo_requerido: str
    materia_genero: str
    cantidad_requerida: int


class AlertaCreate(BaseModel):
    id_usuario: int
    criterio_titulo_isbn: str
    radio_km: float = 5.0


class CalificacionCreate(BaseModel):
    id_transaccion: int
    id_emisor: int
    id_receptor: int
    puntuacion: int = Field(..., ge=1, le=5)
    comentario: Optional[str] = ""


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = math.pi / 180
    dlat, dlon = (lat2 - lat1) * r, (lon2 - lon1) * r
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1 * r) * math.cos(lat2 * r) * math.sin(dlon / 2) ** 2
    return round(12742 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


# ==================== FRONTEND ====================
@app.get("/")
def servir_frontend():
    for candidato in ("index.html", "index4.html", "Index.html"):
        ruta = BASE_DIR / candidato
        if ruta.exists():
            return FileResponse(ruta)
    htmls = sorted(BASE_DIR.glob("*.html"))
    if htmls:
        return FileResponse(htmls[0])
    return JSONResponse(
        status_code=404,
        content={
            "error": "No se encontró ningún archivo .html en la raíz del proyecto",
            "archivos_encontrados": [p.name for p in BASE_DIR.iterdir()],
        },
    )


# ==================== USUARIOS Y AUTENTICACIÓN ====================
@app.get("/api/usuarios")
def listar_usuarios():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id_usuario, nombre, correo, tipo_usuario, reputacion_promedio, inasistencias, cuenta_bloqueada FROM Usuario"
        ).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/usuarios/login")
def login_usuario(data: LoginReq):
    correo = data.correo.strip().lower()
    with get_db() as conn:
        u = conn.execute("SELECT * FROM Usuario WHERE LOWER(correo) = ?", (correo,)).fetchone()
        if not u or u["contrasena_hash"] != hash_pw(data.contrasena):
            raise HTTPException(401, "Correo institucional o contraseña incorrectos.")
        usuario = dict(u)
        usuario.pop("contrasena_hash", None)
        return {"mensaje": "Sesión iniciada", "usuario": usuario}


@app.post("/api/usuarios/registro")
def registrar_usuario(data: RegistroReq):
    correo = data.correo.strip().lower()
    if not re.match(r"^[\w\.-]+@([\w-]+\.)+(edu\.mx|edu)$", correo):
        raise HTTPException(400, "Debes usar un correo institucional válido (.edu.mx o .edu).")
    with get_db() as conn:
        if conn.execute("SELECT 1 FROM Usuario WHERE LOWER(correo) = ?", (correo,)).fetchone():
            raise HTTPException(400, "Ese correo ya está registrado.")
        cur = conn.execute(
            "INSERT INTO Usuario (nombre, correo, contrasena_hash, tipo_usuario) VALUES (?,?,?,?)",
            (data.nombre.strip(), correo, hash_pw(data.contrasena), data.tipo_usuario),
        )
        uid = cur.lastrowid
        if data.tipo_usuario == "Institucion":
            cct = (data.clave_cct_registro or f"CCT-{uid}").strip()
            direccion = (data.direccion_fisica or "Campus Institucional").strip()
            conn.execute("INSERT INTO Institucion VALUES (?,?,?,?)", (uid, data.nombre.strip(), cct, direccion))
        u = dict(conn.execute("SELECT * FROM Usuario WHERE id_usuario = ?", (uid,)).fetchone())
        u.pop("contrasena_hash", None)
        return {"mensaje": "Cuenta creada correctamente", "usuario": u}


# ==================== LIBROS E ISBN ====================
@app.get("/api/libros")
def listar_libros(
    q: str = "",
    lat: float = 20.6767,
    lon: float = -103.3475,
    radio_km: float = 50.0,
    solo_disponibles: bool = True,
):
    with get_db() as conn:
        sql = """
            SELECT l.*, u.nombre AS propietario_nombre, u.reputacion_promedio
            FROM Libro l
            JOIN Usuario u ON l.id_propietario = u.id_usuario
        """
        rows = conn.execute(sql).fetchall()
        res = []
        term = q.strip().lower()
        for r in rows:
            item = dict(r)
            if solo_disponibles and not item["disponibilidad"]:
                continue
            dist = haversine(lat, lon, item["latitud"], item["longitud"])
            if dist > radio_km:
                continue
            if term and not any(
                term in str(item[k]).lower() for k in ("titulo", "autor", "materia_genero", "isbn")
            ):
                continue
            item["distancia_km"] = dist
            res.append(item)
        return res


@app.post("/api/libros")
def publicar_libro(data: LibroCreate):
    with get_db() as conn:
        u = conn.execute("SELECT * FROM Usuario WHERE id_usuario = ?", (data.id_propietario,)).fetchone()
        if not u:
            raise HTTPException(404, "Usuario propietario no encontrado.")
        if u["cuenta_bloqueada"] or u["inasistencias"] >= 3:
            raise HTTPException(403, "Cuenta bloqueada por acumulación de inasistencias.")
        cur = conn.execute(
            """INSERT INTO Libro (isbn, titulo, autor, materia_genero, estado_fisico, tipo_transaccion, latitud, longitud, id_propietario)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                data.isbn.strip(),
                data.titulo.strip(),
                data.autor.strip(),
                data.materia_genero.strip(),
                data.estado_fisico,
                data.tipo_transaccion,
                data.latitud,
                data.longitud,
                data.id_propietario,
            ),
        )
        return {"mensaje": "Libro publicado", "id_libro": cur.lastrowid}


@app.get("/api/isbn/{isbn}")
async def consultar_isbn(isbn: str):
    clean = isbn.replace("-", "").strip()
    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{clean}&format=json&jscmd=data"
    async with httpx.AsyncClient(timeout=8.0) as client:
        r = await client.get(url)
        data = r.json().get(f"ISBN:{clean}")
        if not data:
            raise HTTPException(404, "ISBN no encontrado en OpenLibrary.")
        return {
            "isbn": clean,
            "titulo": data.get("title", ""),
            "autor": ", ".join(a.get("name", "") for a in data.get("authors", [])),
            "materia": (data.get("subjects") or [{}])[0].get("name", "General"),
        }


# ==================== TRANSACCIONES Y CALIFICACIONES ====================
@app.get("/api/transacciones")
def listar_transacciones():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT t.*, l.titulo AS libro_titulo, l.tipo_transaccion, l.id_propietario,
                   us.nombre AS solicitante_nombre, up.nombre AS propietario_nombre,
                   EXISTS(SELECT 1 FROM Calificacion c WHERE c.id_transaccion = t.id_transaccion) AS calificado
            FROM Transaccion t
            JOIN Libro l ON t.id_libro_solicitado = l.id_libro
            JOIN Usuario us ON t.id_solicitante = us.id_usuario
            JOIN Usuario up ON l.id_propietario = up.id_usuario
            ORDER BY t.id_transaccion DESC
        """).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/transacciones")
def crear_transaccion(data: TransaccionCreate):
    with get_db() as conn:
        sol = conn.execute("SELECT * FROM Usuario WHERE id_usuario = ?", (data.id_solicitante,)).fetchone()
        lib = conn.execute("SELECT * FROM Libro WHERE id_libro = ?", (data.id_libro_solicitado,)).fetchone()
        if not sol or not lib:
            raise HTTPException(404, "Usuario o libro no encontrado.")
        if sol["cuenta_bloqueada"] or sol["inasistencias"] >= 3:
            raise HTTPException(403, "Tu cuenta está bloqueada por 3 inasistencias.")
        if lib["id_propietario"] == data.id_solicitante:
            raise HTTPException(400, "No puedes solicitar tu propio libro.")
        if not lib["disponibilidad"]:
            raise HTTPException(400, "Este ejemplar ya no está disponible.")
        conn.execute("UPDATE Libro SET disponibilidad = 0 WHERE id_libro = ?", (data.id_libro_solicitado,))
        cur = conn.execute(
            "INSERT INTO Transaccion (id_libro_solicitado, id_libro_ofrecido, id_solicitante) VALUES (?,?,?)",
            (data.id_libro_solicitado, data.id_libro_ofrecido, data.id_solicitante),
        )
        return {"mensaje": "Solicitud creada", "id_transaccion": cur.lastrowid}


@app.put("/api/transacciones/{id_tx}/{accion}")
def actualizar_transaccion(id_tx: int, accion: str, id_usuario_infractor: Optional[int] = None):
    with get_db() as conn:
        tx = conn.execute("SELECT * FROM Transaccion WHERE id_transaccion = ?", (id_tx,)).fetchone()
        if not tx:
            raise HTTPException(404, "Transacción no encontrada.")
        if accion == "aceptar":
            qr = f"SP-QR-{id_tx}-{uuid.uuid4().hex[:6].upper()}"
            conn.execute("UPDATE Transaccion SET estatus = 'Aceptado', codigo_qr = ? WHERE id_transaccion = ?", (qr, id_tx))
        elif accion == "confirmar-entrega":
            conn.execute(
                "UPDATE Transaccion SET estatus = 'Concretado', fecha_entrega = ? WHERE id_transaccion = ?",
                (datetime.now().isoformat(), id_tx),
            )
        elif accion in ("cancelar", "inasistencia"):
            conn.execute("UPDATE Transaccion SET estatus = 'Cancelado' WHERE id_transaccion = ?", (id_tx,))
            conn.execute("UPDATE Libro SET disponibilidad = 1 WHERE id_libro = ?", (tx["id_libro_solicitado"],))
            if accion == "inasistencia" and id_usuario_infractor:
                conn.execute(
                    """UPDATE Usuario
                       SET inasistencias = inasistencias + 1,
                           cuenta_bloqueada = CASE WHEN inasistencias + 1 >= 3 THEN 1 ELSE cuenta_bloqueada END
                       WHERE id_usuario = ?""",
                    (id_usuario_infractor,),
                )
        else:
            raise HTTPException(400, "Acción no válida.")
        return {"mensaje": f"Transacción actualizada ({accion})"}


@app.post("/api/calificaciones")
def calificar(data: CalificacionCreate):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO Calificacion (id_transaccion, id_emisor, id_receptor, puntuacion, comentario) VALUES (?,?,?,?,?)",
            (data.id_transaccion, data.id_emisor, data.id_receptor, data.puntuacion, data.comentario),
        )
        prom = conn.execute(
            "SELECT ROUND(AVG(puntuacion), 2) FROM Calificacion WHERE id_receptor = ?", (data.id_receptor,)
        ).fetchone()[0]
        if prom is not None:
            conn.execute("UPDATE Usuario SET reputacion_promedio = ? WHERE id_usuario = ?", (prom, data.id_receptor))
        return {"mensaje": "Calificación registrada", "reputacion_promedio": prom}


# ==================== INSTITUCIONES Y ALERTAS ====================
@app.get("/api/necesidades")
def listar_necesidades():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT n.*, i.nombre_oficial, i.clave_cct_registro, i.direccion_fisica
            FROM NecesidadInstitucional n
            JOIN Institucion i ON n.id_institucion = i.id_institucion
            WHERE n.estatus_necesidad = 'Activa'
            ORDER BY n.id_necesidad DESC
        """).fetchall()
        return [dict(r) for r in rows]


@app.post("/api/necesidades")
def crear_necesidad(data: NecesidadCreate):
    with get_db() as conn:
        inst = conn.execute("SELECT 1 FROM Institucion WHERE id_institucion = ?", (data.id_institucion,)).fetchone()
        if not inst:
            raise HTTPException(403, "Solo cuentas de tipo Institución pueden publicar requerimientos.")
        cur = conn.execute(
            "INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida) VALUES (?,?,?,?)",
            (data.id_institucion, data.titulo_requerido, data.materia_genero, data.cantidad_requerida),
        )
        return {"mensaje": "Necesidad institucional publicada", "id_necesidad": cur.lastrowid}


@app.post("/api/alertas")
def crear_alerta(data: AlertaCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO Alerta (id_usuario, criterio_titulo_isbn, radio_km) VALUES (?,?,?)",
            (data.id_usuario, data.criterio_titulo_isbn, data.radio_km),
        )
        return {"mensaje": "Alerta registrada", "id_alerta": cur.lastrowid}