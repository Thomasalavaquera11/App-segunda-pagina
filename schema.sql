CREATE TABLE Usuario (
    id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre VARCHAR(100) NOT NULL,
    correo VARCHAR(150) UNIQUE NOT NULL,
    contrasena_hash VARCHAR(255) NOT NULL,
    tipo_usuario VARCHAR(20) CHECK(tipo_usuario IN ('Estudiante', 'Institucion')) NOT NULL,
    reputacion_promedio FLOAT DEFAULT 5.0,
    inasistencias INTEGER DEFAULT 0,
    cuenta_bloqueada BOOLEAN DEFAULT 0
);

CREATE TABLE Institucion (
    id_institucion INTEGER PRIMARY KEY,
    nombre_oficial VARCHAR(150) NOT NULL,
    clave_cct_registro VARCHAR(50) UNIQUE NOT NULL,
    direccion_fisica VARCHAR(255) NOT NULL,
    FOREIGN KEY (id_institucion) REFERENCES Usuario(id_usuario)
);

CREATE TABLE Libro (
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

CREATE TABLE Transaccion (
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

CREATE TABLE NecesidadInstitucional (
    id_necesidad INTEGER PRIMARY KEY AUTOINCREMENT,
    id_institucion INTEGER NOT NULL,
    titulo_requerido VARCHAR(200) NOT NULL,
    materia_genero VARCHAR(100) NOT NULL,
    cantidad_requerida INTEGER NOT NULL,
    estatus_necesidad VARCHAR(20) CHECK(estatus_necesidad IN ('Activa', 'Cubierta')) DEFAULT 'Activa',
    FOREIGN KEY (id_institucion) REFERENCES Institucion(id_institucion)
);

CREATE TABLE Alerta (
    id_alerta INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario INTEGER NOT NULL,
    criterio_titulo_isbn VARCHAR(150) NOT NULL,
    radio_km FLOAT DEFAULT 5.0,
    activa BOOLEAN DEFAULT 1,
    FOREIGN KEY (id_usuario) REFERENCES Usuario(id_usuario)
);

CREATE TABLE Calificacion (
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