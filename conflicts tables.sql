-- Si la table existe déjà mais manque la colonne
ALTER TABLE Planning_Conflicts
ADD COLUMN IF NOT EXISTS date_assignee DATE;

-- Si tu préfères repartir à zéro (supprime tout et recrée)
DROP TABLE IF EXISTS Planning_Conflicts;

CREATE TABLE Planning_Conflicts (
    id SERIAL PRIMARY KEY,
    id_examen INT REFERENCES Examen(id_examen),
    module_nom TEXT,
    nb_etudiants INT,
    date_assignee DATE,
    date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE IF NOT EXISTS Surveillance_Conflicts (
    id SERIAL PRIMARY KEY,
    id_examen INT REFERENCES Examen(id_examen),
    id_enseignant INT REFERENCES Enseignant(id_enseignant),
    enseignant_nom TEXT,
    date_examen DATE,
    nb_surveillances_jour INT,
    date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);