import math
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="API Segunda Página v1.0", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_NAME = "segunda_pagina.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE IF NOT EXISTS Usuario (
        id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre TEXT NOT NULL,
        correo TEXT UNIQUE NOT NULL,
        contrasena_hash TEXT NOT NULL,
        tipo_usuario TEXT NOT NULL,
        reputacion_promedio REAL DEFAULT 5.0,
        inasistencias INTEGER DEFAULT 0,
        cuenta_bloqueada INTEGER DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS Institucion (
        id_institucion INTEGER PRIMARY KEY,
        nombre_oficial TEXT NOT NULL,
        clave_cct_registro TEXT UNIQUE NOT NULL,
        direccion_fisica TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS Libro (
        id_libro INTEGER PRIMARY KEY AUTOINCREMENT,
        isbn TEXT NOT NULL,
        titulo TEXT NOT NULL,
        autor TEXT NOT NULL,
        materia_genero TEXT NOT NULL,
        estado_fisico TEXT NOT NULL,
        tipo_transaccion TEXT NOT NULL,
        disponibilidad INTEGER DEFAULT 1,
        latitud REAL NOT NULL,
        longitud REAL NOT NULL,
        id_propietario INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS Transaccion (
        id_transaccion INTEGER PRIMARY KEY AUTOINCREMENT,
        id_libro_solicitado INTEGER NOT NULL,
        id_libro_ofrecido INTEGER,
        id_solicitante INTEGER NOT NULL,
        estatus TEXT DEFAULT 'Pendiente',
        codigo_qr TEXT,
        fecha_solicitud TEXT DEFAULT CURRENT_TIMESTAMP,
        fecha_entrega TEXT
    );
    CREATE TABLE IF NOT EXISTS NecesidadInstitucional (
        id_necesidad INTEGER PRIMARY KEY AUTOINCREMENT,
        id_institucion INTEGER NOT NULL,
        titulo_requerido TEXT NOT NULL,
        materia_genero TEXT NOT NULL,
        cantidad_requerida INTEGER NOT NULL,
        estatus_necesidad TEXT DEFAULT 'Activa'
    );
    CREATE TABLE IF NOT EXISTS Alerta (
        id_alerta INTEGER PRIMARY KEY AUTOINCREMENT,
        id_usuario INTEGER NOT NULL,
        criterio_titulo_isbn TEXT NOT NULL,
        radio_km REAL DEFAULT 5.0,
        activa INTEGER DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS Calificacion (
        id_calificacion INTEGER PRIMARY KEY AUTOINCREMENT,
        id_transaccion INTEGER NOT NULL,
        id_emisor INTEGER NOT NULL,
        id_receptor INTEGER NOT NULL,
        puntuacion INTEGER NOT NULL,
        comentario TEXT
    );
    """)
    
    # Datos semilla del Diagrama de Objetos (Sección 2.7 del PDF)
    if cur.execute("SELECT COUNT(*) FROM Usuario").fetchone()[0] == 0:
        cur.execute("""
            INSERT INTO Usuario (id_usuario, nombre, correo, contrasena_hash, tipo_usuario, reputacion_promedio, inasistencias, cuenta_bloqueada)
            VALUES 
            (101, 'Stephany Ramírez', 'stephany.ramirez@comunidad.edu.mx', 'hash123', 'Estudiante', 4.9, 0, 0),
            (102, 'Ana Gómez', 'ana.gomez@comunidad.edu.mx', 'hash123', 'Estudiante', 5.0, 0, 0),
            (103, 'Biblioteca Central UAC', 'biblioteca@comunidad.edu.mx', 'hash123', 'Institucion', 5.0, 0, 0)
        """)
        cur.execute("""
            INSERT INTO Institucion (id_institucion, nombre_oficial, clave_cct_registro, direccion_fisica)
            VALUES (103, 'Biblioteca Universidad Cuauhtémoc', '14PSU0045K', 'Av. del Bajío 5901, Zapopan, Jal.')
        """)
        cur.execute("""
            INSERT INTO Libro (id_libro, isbn, titulo, autor, materia_genero, estado_fisico, tipo_transaccion, disponibilidad, latitud, longitud, id_propietario)
            VALUES 
            (501, '978-607-31-0174-8', 'Ingeniería de Software', 'Ian Sommerville', 'Ingeniería / Sistemas', 'Excelente', 'Intercambio', 1, 20.6767, -103.3475, 101),
            (508, '978-844-81-5642-8', 'Redes de Computadoras', 'Andrew Tanenbaum', 'Redes / Telemática', 'Bueno', 'Intercambio', 1, 20.6780, -103.3490, 102),
            (509, '978-607-15-0322-0', 'Cálculo de una Variable', 'James Stewart', 'Matemáticas', 'Bueno', 'Donacion', 1, 20.6750, -103.3460, 101)
        """)
        cur.execute("""
            INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida, estatus_necesidad)
            VALUES (103, 'Fundamentos de Bases de Datos', 'Ingeniería / Sistemas', 5, 'Activa')
        """)
    conn.commit()
    conn.close()

init_db()

# ================= MODELOS PYDANTIC =================
class UsuarioCreate(BaseModel):
    nombre: str
    correo: str
    contrasena: str
    tipo_usuario: str = "Estudiante"
    nombre_oficial: Optional[str] = None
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
    comentario: str

# ================= SERVICIO GEOLOCALIZACIÓN (Haversine) =================
def calcular_proximidad_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2)**2
    return round(R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)

# ================= GESTOR USUARIOS & REPUTACIÓN =================
@app.post("/api/usuarios/registro")
def registrar_usuario(u: UsuarioCreate):
    # Regla de Negocio 1: Validación de Correo Institucional
    if not re.match(r"^[\w\.-]+@([\w-]+\.)+(edu\.mx|edu)$", u.correo):
        raise HTTPException(status_code=400, detail="Debe usar un correo institucional válido (.edu.mx / .edu)")
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO Usuario (nombre, correo, contrasena_hash, tipo_usuario) VALUES (?, ?, ?, ?)",
            (u.nombre, u.correo, u.contrasena, u.tipo_usuario)
        )
        uid = cur.lastrowid
        if u.tipo_usuario == "Institucion":
            cur.execute(
                "INSERT INTO Institucion (id_institucion, nombre_oficial, clave_cct_registro, direccion_fisica) VALUES (?, ?, ?, ?)",
                (uid, u.nombre_oficial or u.nombre, u.clave_cct_registro or f"CCT-{uid}", u.direccion_fisica or "Sin dirección")
            )
        conn.commit()
        return {"mensaje": "Usuario registrado", "id_usuario": uid}
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=400, detail="El correo o clave CCT ya está registrado")
    finally:
        conn.close()

@app.get("/api/usuarios")
def listar_usuarios():
    conn = get_db()
    rows = conn.execute("SELECT * FROM Usuario").fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ================= GESTOR CATÁLOGO & INVENTARIO (CU_01, CU_02, CU_04) =================
@app.get("/api/isbn/{isbn}")
async def consultar_isbn_externo(isbn: str):
    clean_isbn = isbn.replace("-", "").strip()
    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{clean_isbn}&format=json&jscmd=data"
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, timeout=5.0)
        data = resp.json()
        key = f"ISBN:{clean_isbn}"
        if key in data:
            info = data[key]
            return {
                "encontrado": True,
                "titulo": info.get("title", ""),
                "autor": ", ".join([a["name"] for a in info.get("authors", [])]) or "Autor Desconocido",
                "materia_genero": info.get("subjects", [{"name": "General"}])[0]["name"]
            }
    return {"encontrado": False, "mensaje": "ISBN no encontrado en OpenLibrary; ingrese manualmente."}

@app.post("/api/libros")
def publicar_libro(libro: LibroCreate):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO Libro (isbn, titulo, autor, materia_genero, estado_fisico, tipo_transaccion, disponibilidad, latitud, longitud, id_propietario)
        VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
    """, (libro.isbn, libro.titulo, libro.autor, libro.materia_genero, libro.estado_fisico, libro.tipo_transaccion, libro.latitud, libro.longitud, libro.id_propietario))
    libro_id = cur.lastrowid

    # Evaluar alertas activas (RF08)
    alertas = cur.execute("SELECT * FROM Alerta WHERE activa = 1").fetchall()
    notificaciones = []
    for a in alertas:
        if a["criterio_titulo_isbn"].lower() in libro.titulo.lower() or a["criterio_titulo_isbn"] == libro.isbn:
            notificaciones.append(f"Alerta #{a['id_alerta']} activada para usuario {a['id_usuario']}")
    conn.commit()
    conn.close()
    return {"mensaje": "Libro publicado exitosamente", "id_libro": libro_id, "alertas_disparadas": notificaciones}

@app.get("/api/libros")
def buscar_libros(q: str = "", lat: float = 20.6767, lon: float = -103.3475, radio_km: float = 50.0, solo_disponibles: bool = True):
    conn = get_db()
    query = """
        SELECT l.*, u.nombre as propietario_nombre, u.reputacion_promedio 
        FROM Libro l JOIN Usuario u ON l.id_propietario = u.id_usuario
    """
    rows = conn.execute(query).fetchall()
    conn.close()
    resultados = []
    for r in rows:
        item = dict(r)
        if solo_disponibles and not item["disponibilidad"]:
            continue
        dist = calcular_proximidad_km(lat, lon, item["latitud"], item["longitud"])
        item["distancia_km"] = dist
        match_texto = (q.lower() in item["titulo"].lower() or q.lower() in item["autor"].lower() or q.lower() in item["materia_genero"].lower() or q in item["isbn"])
        if match_texto and dist <= radio_km:
            resultados.append(item)
    return sorted(resultados, key=lambda x: x["distancia_km"])

@app.post("/api/necesidades")
def publicar_necesidad(nec: NecesidadCreate):
    conn = get_db()
    user = conn.execute("SELECT tipo_usuario FROM Usuario WHERE id_usuario = ?", (nec.id_institucion,)).fetchone()
    if not user or user["tipo_usuario"] != "Institucion":
        conn.close()
        raise HTTPException(status_code=403, detail="Acceso denegado: Se requiere cuenta institucional verificada (CU_04)")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO NecesidadInstitucional (id_institucion, titulo_requerido, materia_genero, cantidad_requerida) VALUES (?, ?, ?, ?)",
        (nec.id_institucion, nec.titulo_requerido, nec.materia_genero, nec.cantidad_requerida)
    )
    conn.commit()
    conn.close()
    return {"mensaje": "Necesidad institucional publicada"}

@app.get("/api/necesidades")
def listar_necesidades():
    conn = get_db()
    rows = conn.execute("""
        SELECT n.*, i.nombre_oficial, i.clave_cct_registro 
        FROM NecesidadInstitucional n JOIN Institucion i ON n.id_institucion = i.id_institucion
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.post("/api/alertas")
def crear_alerta(a: AlertaCreate):
    conn = get_db()
    conn.execute("INSERT INTO Alerta (id_usuario, criterio_titulo_isbn, radio_km) VALUES (?, ?, ?)", (a.id_usuario, a.criterio_titulo_isbn, a.radio_km))
    conn.commit()
    conn.close()
    return {"mensaje": "Alerta configurada"}

# ================= GESTOR TRANSACCIONES (CU_03 & Diagrama de Estados 3.1) =================
@app.post("/api/transacciones")
def solicitar_transaccion(tx: TransaccionCreate):
    conn = get_db()
    cur = conn.cursor()
    # Regla de Negocio 3: Verificar inasistencias < 3
    solicitante = cur.execute("SELECT * FROM Usuario WHERE id_usuario = ?", (tx.id_solicitante,)).fetchone()
    if not solicitante or solicitante["cuenta_bloqueada"] or solicitante["inasistencias"] >= 3:
        conn.close()
        raise HTTPException(status_code=403, detail="Cuenta bloqueada por acumular 3 o más inasistencias.")

    # Regla de Negocio 2: Disponibilidad Única
    libro = cur.execute("SELECT * FROM Libro WHERE id_libro = ?", (tx.id_libro_solicitado,)).fetchone()
    if not libro or not libro["disponibilidad"]:
        conn.close()
        raise HTTPException(status_code=409, detail="El ejemplar ya no está disponible o está en Proceso de Entrega.")

    if libro["id_propietario"] == tx.id_solicitante:
        conn.close()
        raise HTTPException(status_code=400, detail="No puedes solicitar tu propio libro.")

    cur.execute("""
        INSERT INTO Transaccion (id_libro_solicitado, id_libro_ofrecido, id_solicitante, estatus)
        VALUES (?, ?, ?, 'Pendiente')
    """, (tx.id_libro_solicitado, tx.id_libro_ofrecido, tx.id_solicitante))
    tx_id = cur.lastrowid
    # Bloquear ejemplar (disponibilidad = False)
    cur.execute("UPDATE Libro SET disponibilidad = 0 WHERE id_libro = ?", (tx.id_libro_solicitado,))
    conn.commit()
    conn.close()
    return {"mensaje": "Solicitud creada en estado Pendiente", "id_transaccion": tx_id}

@app.get("/api/transacciones")
def listar_transacciones():
    conn = get_db()
    rows = conn.execute("""
        SELECT t.*, l.titulo as libro_titulo, l.tipo_transaccion, l.id_propietario,
               u_sol.nombre as solicitante_nombre, u_prop.nombre as propietario_nombre
        FROM Transaccion t
        JOIN Libro l ON t.id_libro_solicitado = l.id_libro
        JOIN Usuario u_sol ON t.id_solicitante = u_sol.id_usuario
        JOIN Usuario u_prop ON l.id_propietario = u_prop.id_usuario
        ORDER BY t.id_transaccion DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.put("/api/transacciones/{id_tx}/aceptar")
def aceptar_solicitud(id_tx: int):
    conn = get_db()
    qr = f"SP-QR-{id_tx}-{uuid.uuid4().hex[:6].upper()}"
    conn.execute("UPDATE Transaccion SET estatus = 'Aceptado', codigo_qr = ? WHERE id_transaccion = ?", (qr, id_tx))
    conn.commit()
    conn.close()
    return {"mensaje": "Solicitud aceptada", "codigo_qr": qr}

@app.put("/api/transacciones/{id_tx}/confirmar-entrega")
def confirmar_entrega(id_tx: int):
    conn = get_db()
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("UPDATE Transaccion SET estatus = 'Concretado', fecha_entrega = ? WHERE id_transaccion = ?", (ahora, id_tx))
    conn.commit()
    conn.close()
    return {"mensaje": "Entrega confirmada vía QR. Calificación mutua habilitada."}

@app.put("/api/transacciones/{id_tx}/cancelar")
def rechazar_o_cancelar(id_tx: int):
    conn = get_db()
    tx = conn.execute("SELECT id_libro_solicitado FROM Transaccion WHERE id_transaccion = ?", (id_tx,)).fetchone()
    if tx:
        conn.execute("UPDATE Transaccion SET estatus = 'Cancelado' WHERE id_transaccion = ?", (id_tx,))
        conn.execute("UPDATE Libro SET disponibilidad = 1 WHERE id_libro = ?", (tx["id_libro_solicitado"],))
    conn.commit()
    conn.close()
    return {"mensaje": "Transacción cancelada y disponibilidad restaurada"}

@app.put("/api/transacciones/{id_tx}/inasistencia")
def reportar_inasistencia(id_tx: int, id_usuario_infractor: int):
    conn = get_db()
    tx = conn.execute("SELECT id_libro_solicitado FROM Transaccion WHERE id_transaccion = ?", (id_tx,)).fetchone()
    conn.execute("UPDATE Transaccion SET estatus = 'Cancelado' WHERE id_transaccion = ?", (id_tx,))
    if tx:
        conn.execute("UPDATE Libro SET disponibilidad = 1 WHERE id_libro = ?", (tx["id_libro_solicitado"],))
    conn.execute("UPDATE Usuario SET inasistencias = inasistencias + 1 WHERE id_usuario = ?", (id_usuario_infractor,))
    conn.execute("UPDATE Usuario SET cuenta_bloqueada = 1 WHERE id_usuario = ? AND inasistencias >= 3", (id_usuario_infractor,))
    conn.commit()
    conn.close()
    return {"mensaje": "Inasistencia registrada y disponibilidad restaurada"}

# ================= CALIFICACIONES & IMPACTO ODS 12 (RF07, RF09) =================
@app.post("/api/calificaciones")
def calificar_usuario(cal: CalificacionCreate):
    conn = get_db()
    tx = conn.execute("SELECT estatus FROM Transaccion WHERE id_transaccion = ?", (cal.id_transaccion,)).fetchone()
    if not tx or tx["estatus"] != "Concretado":
        conn.close()
        raise HTTPException(status_code=400, detail="Solo se pueden calificar transacciones en estado 'Concretado'")
    conn.execute(
        "INSERT INTO Calificacion (id_transaccion, id_emisor, id_receptor, puntuacion, comentario) VALUES (?, ?, ?, ?, ?)",
        (cal.id_transaccion, cal.id_emisor, cal.id_receptor, cal.puntuacion, cal.comentario)
    )
    avg = conn.execute("SELECT AVG(puntuacion) as prom FROM Calificacion WHERE id_receptor = ?", (cal.id_receptor,)).fetchone()["prom"]
    conn.execute("UPDATE Usuario SET reputacion_promedio = ? WHERE id_usuario = ?", (round(avg, 2), cal.id_receptor))
    conn.commit()
    conn.close()
    return {"mensaje": "Calificación registrada y reputación actualizada"}

@app.get("/api/impacto")
def metricas_impacto():
    conn = get_db()
    libros_totales = conn.execute("SELECT COUNT(*) FROM Libro").fetchone()[0]
    concretados = conn.execute("SELECT COUNT(*) FROM Transaccion WHERE estatus = 'Concretado'").fetchone()[0]
    conn.close()
    # Estimación ODS 12: ~0.65 kg de papel/residuos evitados y ~$450 MXN ahorrados por libro reutilizado
    return {
        "libros_registrados": libros_totales,
        "intercambios_concretados": concretados,
        "kg_residuos_evitados": round((libros_totales + concretados) * 0.65, 2),
        "ahorro_estimado_mxn": concretados * 450
    }

from fastapi.responses import FileResponse

@app.get("/")
def servir_frontend():
    return FileResponse("index.html")