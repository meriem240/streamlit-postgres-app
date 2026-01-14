import streamlit as st
import psycopg2
import pandas as pd
import plotly.express as px
import time
from datetime import date

# --- Configuration de la page ---
st.set_page_config(
    page_title="Optimisation Emplois du Temps Examens",
    page_icon="📚",
    layout="wide"
)

# --- Connexion globale ---
conn = psycopg2.connect(
    st.secrets["DATABASE_URL"],
    sslmode="require",
    connect_timeout=5
)
conn.autocommit = True
cur = conn.cursor()

# --- Création des tables pour erreurs et surcharges (exécutée une fois au démarrage) ---
cur.execute("""
    CREATE TABLE IF NOT EXISTS Generation_Errors (
        id SERIAL PRIMARY KEY,
        operation TEXT,
        error_message TEXT,
        date_erreur TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
""")

cur.execute("""
    CREATE TABLE IF NOT EXISTS Surveillance_Conflicts (
        id SERIAL PRIMARY KEY,
        id_examen INT,
        id_enseignant INT,
        enseignant_nom TEXT,
        date_examen DATE,
        nb_surveillances_jour INT,
        date_creation TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
""")
conn.commit()

# --- Titre ---
st.title("📚 Plateforme d'Optimisation des Emplois du Temps d'Examens")
st.markdown("**Projet universitaire - Génération automatique avec respect des contraintes**")

# --- Navigation ---
page = st.sidebar.selectbox(
    "Navigation",
    ["Accueil", "Administrateur", "Chef de département", "Étudiant", "Professeur", "Vice-doyen / Doyen"]
)

# ==================== ACCUEIL ====================
if page == "Accueil":
    st.header("Bienvenue !")
    st.write("Application complète pour la gestion du planning d'examens.")
    col1, col2, col3 = st.columns(3)
    with col1: st.metric("Étudiants", "13 000")
    with col2: st.metric("Formations", "196")
    with col3: st.metric("Salles", "150")
    st.success("Prêt à l'emploi !")

# ==================== ADMINISTRATEUR ====================
elif page == "Administrateur":
    st.header("👨‍💼 Administrateur - Gestion globale")

    st.write("Actions principales pour générer et contrôler l'emploi du temps")

    # Choix des dates
    col1, col2 = st.columns(2)
    with col1:
        date_debut = st.date_input(
            "Date de début de la période d'examens",
            value=date(2026, 1, 12),
            min_value=date(2026, 1, 1),
            max_value=date(2026, 12, 31)
        )
    with col2:
        date_fin = st.date_input(
            "Date de fin de la période d'examens",
            value=date(2026, 1, 31),
            min_value=date_debut,
            max_value=date(2026, 12, 31)
        )

    # Bouton génération complète + vidage des tables d'erreurs
    if st.button("Générer automatiquement l'emploi du temps + surveillances"):
        if date_debut > date_fin:
            st.error("La date de début doit être antérieure ou égale à la date de fin.")
        else:
            # Vider les tables d'erreurs AVANT la génération
            cur.execute("TRUNCATE TABLE Generation_Errors RESTART IDENTITY;")
            cur.execute("TRUNCATE TABLE Surveillance_Conflicts RESTART IDENTITY;")
            conn.commit()

            st.info("Tables d'erreurs vidées pour cette nouvelle génération.")

            try:
                with st.spinner("Génération du planning en cours..."):
                    start = time.time()
                    cur.execute(f"SELECT generate_planning('{date_debut}', '{date_fin}');")
                    conn.commit()
                    planning_time = time.time() - start

                with st.spinner("Attribution des surveillances..."):
                    start = time.time()
                    cur.execute("SELECT generate_surveillances();")
                    conn.commit()
                    surv_time = time.time() - start

                total_time = planning_time + surv_time
                st.success(f"✅ Génération complète terminée en {total_time:.1f} secondes !")
                st.balloons()

            except psycopg2.Error as e:
                error_msg = str(e)
                st.error(f"Erreur lors de la génération : {error_msg}")

                # Stockage de l'erreur
                cur.execute("""
                    INSERT INTO Generation_Errors (operation, error_message)
                    VALUES (%s, %s)
                """, ("planning + surveillances", error_msg))
                conn.commit()

                st.warning("L'erreur a été enregistrée dans Generation_Errors.")

    # Bouton pour voir les erreurs de génération
    if st.button("Voir les erreurs de génération"):
        erreurs = pd.read_sql("""
            SELECT * FROM Generation_Errors 
            ORDER BY date_erreur DESC 
            LIMIT 10
        """, conn)

        if not erreurs.empty:
            st.dataframe(erreurs, use_container_width=True)
        else:
            st.info("Aucune erreur enregistrée")

    # Détecter conflits
    if st.button("Détecter les conflits"):
        with st.spinner("Analyse des conflits..."):
            conflits = pd.read_sql("""
                SELECT d.nom AS departement, COUNT(DISTINCT i.id_etudiant) AS conflits
                FROM Inscription i
                JOIN Examen e ON e.id_module = i.id_module
                JOIN Planning_Examen pe ON pe.id_examen = e.id_examen
                JOIN Creneau c ON c.id_creneau = pe.id_creneau
                JOIN Module m ON m.id_module = e.id_module
                JOIN Formation f ON f.id_formation = m.id_formation
                JOIN Departement d ON d.id_departement = f.id_departement
                GROUP BY i.id_etudiant, c.date_examen, d.nom
                HAVING COUNT(*) > 1
            """, conn)

        if conflits.empty:
            st.success("Aucun conflit détecté")
        else:
            st.warning(f"{len(conflits)} conflits trouvés")
            st.dataframe(conflits, use_container_width=True)

# ==================== CHEF DE DÉPARTEMENT ====================
elif page == "Chef de département":
    st.header("👔 Chef de département")

    depts = pd.read_sql("SELECT nom FROM Departement ORDER BY nom", conn)['nom'].tolist()
    dept = st.selectbox("Département", depts)

    # Bouton Validation
    if st.button("Valider le planning du département"):
        with st.spinner("Vérification des conflits..."):
            conflits_form = pd.read_sql(f"""
                SELECT 
                    sub.formation,
                    COUNT(*) AS nb_conflits
                FROM (
                    SELECT DISTINCT i.id_etudiant, f.nom AS formation
                    FROM Inscription i
                    JOIN Examen e ON e.id_module = i.id_module
                    JOIN Planning_Examen pe ON pe.id_examen = e.id_examen
                    JOIN Creneau c ON c.id_creneau = pe.id_creneau
                    JOIN Module m ON m.id_module = e.id_module
                    JOIN Formation f ON f.id_formation = m.id_formation
                    JOIN Departement d ON d.id_departement = f.id_departement
                    WHERE d.nom = '{dept}'
                    GROUP BY i.id_etudiant, c.date_examen, f.nom
                    HAVING COUNT(*) > 1
                ) sub
                GROUP BY sub.formation
                ORDER BY nb_conflits DESC
            """, conn)

        if conflits_form.empty:
            st.success("✅ Planning validé pour ce département : aucun conflit détecté")
            st.balloons()
        else:
            st.error(f"⚠️ Validation refusée : {len(conflits_form)} formations avec conflits")
            st.dataframe(conflits_form, use_container_width=True)

    # Conflits par formation
    conflits_form = pd.read_sql(f"""
        SELECT 
            sub.formation,
            COUNT(*) AS nb_conflits
        FROM (
            SELECT DISTINCT i.id_etudiant, f.nom AS formation
            FROM Inscription i
            JOIN Examen e ON e.id_module = i.id_module
            JOIN Planning_Examen pe ON pe.id_examen = e.id_examen
            JOIN Creneau c ON c.id_creneau = pe.id_creneau
            JOIN Module m ON m.id_module = e.id_module
            JOIN Formation f ON f.id_formation = m.id_formation
            JOIN Departement d ON d.id_departement = f.id_departement
            WHERE d.nom = '{dept}'
            GROUP BY i.id_etudiant, c.date_examen, f.nom
            HAVING COUNT(*) > 1
        ) sub
        GROUP BY sub.formation
        ORDER BY nb_conflits DESC
    """, conn)

    if not conflits_form.empty:
        st.subheader("⚠️ Conflits par formation")
        fig_conf = px.bar(conflits_form, x='formation', y='nb_conflits',
                          title="Conflits par formation (dans ce département)",
                          color='nb_conflits', color_continuous_scale="OrRd")
        st.plotly_chart(fig_conf, use_container_width=True)
    else:
        st.success("Aucun conflit par formation dans ce département")

    # Tableau planning
    planning_dept = pd.read_sql(f"""
        SELECT 
            c.date_examen::date AS "Date",
            c.heure_debut || ' - ' || c.heure_fin AS "Créneau",
            sa.nom AS "Salle",
            m.nom AS "Module",
            f.nom AS "Formation",
            COUNT(i.id_etudiant) AS "Étudiants"
        FROM Planning_Examen pe
        JOIN Creneau c ON c.id_creneau = pe.id_creneau
        JOIN Salle sa ON sa.id_salle = pe.id_salle
        JOIN Examen e ON e.id_examen = pe.id_examen
        JOIN Module m ON m.id_module = e.id_module
        JOIN Formation f ON f.id_formation = m.id_formation
        JOIN Departement d ON d.id_departement = f.id_departement
        LEFT JOIN Inscription i ON i.id_module = m.id_module
        WHERE d.nom = '{dept}'
        GROUP BY c.date_examen, c.heure_debut, c.heure_fin, sa.nom, m.nom, f.nom
        ORDER BY c.date_examen, c.heure_debut
    """, conn)

    st.dataframe(planning_dept, use_container_width=True)

    # Statistiques des départements
    st.subheader("Statistiques des départements")

    col1, col2 = st.columns(2)

    with col1:
        par_jour = planning_dept.groupby("Date").size().reset_index(name="Examens")
        fig1 = px.bar(par_jour, x="Date", y="Examens", title="Examens par jour")
        st.plotly_chart(fig1, use_container_width=True)

    with col2:
        par_dept = pd.read_sql("""
            SELECT d.nom AS departement, COUNT(*) AS examens
            FROM Planning_Examen pe
            JOIN Examen e ON e.id_examen = pe.id_examen
            JOIN Module m ON m.id_module = e.id_module
            JOIN Formation f ON f.id_formation = m.id_formation
            JOIN Departement d ON d.id_departement = f.id_departement
            GROUP BY d.nom
            ORDER BY examens DESC
        """, conn)

        if not par_dept.empty:
            fig2 = px.pie(par_dept, names='departement', values='examens', title="Répartition globale par département")
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.info("Aucune donnée disponible")

# ==================== ÉTUDIANT ====================
elif page == "Étudiant":
    st.header("🎓 Mon planning personnel")

    col1, col2 = st.columns(2)
    with col1:
        depts = pd.read_sql("SELECT nom FROM Departement ORDER BY nom", conn)['nom'].tolist()
        dept_filter = st.selectbox("Département", ["Tous"] + depts, key="etud_dept")
    with col2:
        formations = pd.read_sql("SELECT id_formation, nom FROM Formation ORDER BY nom", conn)
        formation_filter = st.selectbox("Formation", ["Toutes"] + formations['nom'].tolist(), key="etud_form")

    etudiant_id = st.number_input("ID étudiant", min_value=1, max_value=13000, value=5000, step=1)

    where_clause = f"i.id_etudiant = {etudiant_id}"
    if dept_filter != "Tous": where_clause += f" AND d.nom = '{dept_filter}'"
    if formation_filter != "Toutes":
        fid = formations[formations['nom'] == formation_filter]['id_formation'].iloc[0]
        where_clause += f" AND f.id_formation = {fid}"

    planning_etud = pd.read_sql(f"""
        SELECT 
            c.date_examen::date AS "Date",
            c.heure_debut || ' - ' || c.heure_fin AS "Créneau",
            sa.nom AS "Salle",
            m.nom AS "Module",
            d.nom AS "Département",
            f.nom AS "Formation"
        FROM Inscription i
        JOIN Examen e ON e.id_module = i.id_module
        JOIN Planning_Examen pe ON pe.id_examen = e.id_examen
        JOIN Creneau c ON c.id_creneau = pe.id_creneau
        JOIN Salle sa ON sa.id_salle = pe.id_salle
        JOIN Module m ON m.id_module = e.id_module
        JOIN Formation f ON f.id_formation = m.id_formation
        JOIN Departement d ON d.id_departement = f.id_departement
        WHERE {where_clause}
        ORDER BY c.date_examen, c.heure_debut
    """, conn)

    if planning_etud.empty:
        st.info("Aucun examen trouvé.")
    else:
        st.success(f"{len(planning_etud)} examen(s)")
        st.dataframe(planning_etud, use_container_width=True)

# ==================== PROFESSEUR ====================
elif page == "Professeur":
    st.header("👨‍🏫 Mes surveillances")

    profs = pd.read_sql("SELECT id_enseignant, prenom || ' ' || nom AS nom_complet FROM Enseignant ORDER BY nom", conn)
    prof_nom = st.selectbox("Votre nom", profs['nom_complet'].tolist())
    prof_id = profs[profs['nom_complet'] == prof_nom]['id_enseignant'].iloc[0]

    col1, col2 = st.columns(2)
    with col1:
        depts = pd.read_sql("SELECT nom FROM Departement ORDER BY nom", conn)['nom'].tolist()
        dept_filter = st.selectbox("Département", ["Tous"] + depts, key="prof_dept")
    with col2:
        formations = pd.read_sql("SELECT id_formation, nom FROM Formation ORDER BY nom", conn)
        formation_filter = st.selectbox("Formation", ["Toutes"] + formations['nom'].tolist(), key="prof_form")

    where_clause = f"s.id_enseignant = {prof_id}"
    if dept_filter != "Tous": where_clause += f" AND d.nom = '{dept_filter}'"
    if formation_filter != "Toutes":
        fid = formations[formations['nom'] == formation_filter]['id_formation'].iloc[0]
        where_clause += f" AND f.id_formation = {fid}"

    surv = pd.read_sql(f"""
        SELECT 
            c.date_examen::date AS "Date",
            c.heure_debut || ' - ' || c.heure_fin AS "Créneau",
            sa.nom AS "Salle",
            m.nom AS "Module",
            d.nom AS "Département",
            f.nom AS "Formation",
            COUNT(i.id_etudiant) AS "Étudiants"
        FROM Surveillance s
        JOIN Planning_Examen pe ON pe.id_examen = s.id_examen
        JOIN Creneau c ON c.id_creneau = pe.id_creneau
        JOIN Salle sa ON sa.id_salle = pe.id_salle
        JOIN Examen e ON e.id_examen = pe.id_examen
        JOIN Module m ON m.id_module = e.id_module
        JOIN Formation f ON f.id_formation = m.id_formation
        JOIN Departement d ON d.id_departement = f.id_departement
        LEFT JOIN Inscription i ON i.id_module = m.id_module
        WHERE {where_clause}
        GROUP BY c.date_examen, c.heure_debut, c.heure_fin, sa.nom, m.nom, d.nom, f.nom
        ORDER BY c.date_examen, c.heure_debut
    """, conn)

    st.dataframe(surv, use_container_width=True)
    st.info(f"Total : {len(surv)} surveillances")

# ==================== VICE-DOYEN / DOYEN ====================
elif page == "Vice-doyen / Doyen":
    st.header("👔 Vue stratégique globale - Vice-doyen / Doyen")

    # Occupation globale (tableau seulement)
    st.subheader("🏛️ Occupation globale des salles et amphis")
    occupation = pd.read_sql("""
        SELECT 
            CASE WHEN s.capacite <= 20 THEN 'Salle normale (20 places)'
                 ELSE 'Amphi (>20 places)'
            END AS type_salle,
            COUNT(*) AS nb_examens,
            ROUND(AVG(nb_etudiants)::numeric, 0) AS etudiants_moyen
        FROM (
            SELECT pe.id_salle, COUNT(i.id_etudiant) AS nb_etudiants
            FROM Planning_Examen pe
            JOIN Examen e ON e.id_examen = pe.id_examen
            LEFT JOIN Inscription i ON i.id_module = e.id_module
            GROUP BY pe.id_salle, pe.id_examen
        ) t
        JOIN Salle s ON s.id_salle = t.id_salle
        GROUP BY (s.capacite <= 20)
        ORDER BY nb_examens DESC
    """, conn)
    st.dataframe(occupation, use_container_width=True)

    # Taux conflits par département
    st.subheader("⚠️ Taux de conflits étudiants par département")
    conflits_dept = pd.read_sql("""
        SELECT 
            d.nom AS departement,
            COUNT(DISTINCT etu_conflit.id_etudiant) AS etudiants_avec_conflit,
            COUNT(DISTINCT etu_total.id_etudiant) AS total_etudiants_dept,
            ROUND(
                (COUNT(DISTINCT etu_conflit.id_etudiant)::numeric / 
                 NULLIF(COUNT(DISTINCT etu_total.id_etudiant), 0)) * 100, 2
            ) AS taux_conflit_pourcent
        FROM Departement d
        LEFT JOIN Formation f ON f.id_departement = d.id_departement
        LEFT JOIN Etudiant etu_total ON etu_total.id_formation = f.id_formation
        LEFT JOIN (
            SELECT i.id_etudiant
            FROM Inscription i
            JOIN Examen e ON e.id_module = i.id_module
            JOIN Planning_Examen pe ON pe.id_examen = e.id_examen
            JOIN Creneau c ON c.id_creneau = pe.id_creneau
            GROUP BY i.id_etudiant, c.date_examen
            HAVING COUNT(*) > 1
        ) etu_conflit ON etu_conflit.id_etudiant = etu_total.id_etudiant
        GROUP BY d.id_departement, d.nom
        ORDER BY taux_conflit_pourcent DESC
    """, conn)
    st.dataframe(conflits_dept, use_container_width=True)

    if not conflits_dept.empty:
        fig_conf = px.bar(conflits_dept, x='departement', y='taux_conflit_pourcent',
                          title="Taux de conflits par département (%)",
                          color='taux_conflit_pourcent', color_continuous_scale="Reds")
        st.plotly_chart(fig_conf, use_container_width=True)

    # KPIs académiques
    st.subheader("📈 KPIs académiques")
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Taux global conflits", f"{conflits_dept['taux_conflit_pourcent'].mean():.2f}%")
    with col2:
        nb_exams = pd.read_sql("SELECT COUNT(*) FROM Planning_Examen", conn).iloc[0,0]
        st.metric("Examens planifiés", nb_exams)
    with col3:
        nb_surv = pd.read_sql("SELECT COUNT(*) FROM Surveillance", conn).iloc[0,0]
        nb_profs = pd.read_sql("SELECT COUNT(*) FROM Enseignant", conn).iloc[0,0]
        st.metric("Surveillances / prof", round(nb_surv / nb_profs, 1))
    with col4:
        taux_occ = pd.read_sql("""
            SELECT ROUND(AVG(nb_etudiants::numeric / capacite) * 100, 1)
            FROM (
                SELECT pe.id_examen, s.capacite, COUNT(i.id_etudiant) AS nb_etudiants
                FROM Planning_Examen pe
                JOIN Salle s ON s.id_salle = pe.id_salle
                JOIN Examen e ON e.id_examen = pe.id_examen
                LEFT JOIN Inscription i ON i.id_module = e.id_module
                GROUP BY pe.id_examen, s.capacite
            ) t
        """, conn).iloc[0,0]
        st.metric("Occupation salles", f"{taux_occ}%")

    # Validation finale
    st.subheader("✅ Validation finale de l'emploi du temps")
    if st.button("Valider l'emploi du temps généré"):
        if conflits_dept['taux_conflit_pourcent'].max() == 0:
            st.success("✅ Emploi du temps validé : aucun conflit détecté")
            st.balloons()
        else:
            st.error(f"⚠️ {conflits_dept['taux_conflit_pourcent'].max():.2f}% de conflits dans un département - Validation refusée")

st.caption("Projet réalisé avec PostgreSQL • PL/pgSQL • Python • Streamlit - 2026")