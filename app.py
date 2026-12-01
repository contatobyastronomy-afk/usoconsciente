import os
import base64
import psycopg2
from psycopg2.extras import RealDictCursor
from functools import wraps
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "troque-essa-chave-secreta-2026")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

# ========================================================
# 👑 LISTA DE ADMINISTRADORES
# ========================================================
ADMIN_EMAILS = [
    "thierry@ifs.edu.br",
    "admin@usoconsciente.com",
    "contatobyastronomy@gmail.com",
]

# ========================================================
# 🗄️ CONEXÃO COM O BANCO (PostgreSQL do Supabase)
# ========================================================
DATABASE_URL = os.environ.get("DATABASE_URL")

def get_db_connection():
    if not DATABASE_URL:
        raise Exception("DATABASE_URL não configurada.")
    return psycopg2.connect(DATABASE_URL, sslmode='require')

# ========================================================
# 📍 PINS PADRÃO DO MAPA
# ========================================================
DEFAULT_PINS = [
    {"x": 24.0, "y": 22.0, "titulo": "⚽ Ginásio Esportivo", "descricao": "Ginásio Esportivo do Campus Lagarto.", "tipo": "info", "status": None, "contato": None},
    {"x": 43.0, "y": 11.0, "titulo": "🎾 Garagem de Jogos", "descricao": "Espaço de jogos ao ar livre.", "tipo": "info", "status": None, "contato": None},
    {"x": 49.0, "y": 19.0, "titulo": "🖥 COINF / COIRC", "descricao": "Coordenação de Informática e Coordenação de Infraestrutura.", "tipo": "info", "status": None, "contato": None},
    {"x": 38.0, "y": 27.0, "titulo": "🍽 Refeitório", "descricao": "Espaço para refeições. Também abriga a Vivência e o CLF.", "tipo": "info", "status": None, "contato": None},
    {"x": 52.0, "y": 37.0, "titulo": "📗 Bloco 1 — Administração", "descricao": "Direção Geral (GADM), Direção de Ensino, NAPNE, CRE, Biblioteca e NUSE.", "tipo": "info", "status": None, "contato": None},
    {"x": 61.0, "y": 40.0, "titulo": "🧧 Bloco 2 — Salas de Aula", "descricao": "Salas de Aula 01 a 07. Laboratórios de CAD, Química, Física, Biologia, Desenho de Edificações e Eletromecânica.", "tipo": "info", "status": None, "contato": None},
    {"x": 40.0, "y": 46.0, "titulo": "📘 Bloco 3 — Miniauditório e Labs", "descricao": "Miniauditório, Lab. de Física Aplicada, EAD, CCHS, Salas 08 a 10, Lab. de Matemática Aplicada, Refrigeração, Instalações Elétricas, Ensaios, Eletricidade e Eletrônica.", "tipo": "info", "status": None, "contato": None},
    {"x": 55.0, "y": 32.0, "titulo": "⬛ Bloco 4 — Laboratórios Gerais", "descricao": "Lab. de Metrologia, EMEC, Eletrônica de Potência, Automação, Pneumática, Mat. de Construção, Empreendedorismo, Solos, Inst. Hidráulicas, Instalações Elétricas Residenciais.", "tipo": "info", "status": None, "contato": None},
    {"x": 71.0, "y": 29.0, "titulo": "🏠 COED / COAU", "descricao": "Ateliê de Desenho 1 e 2, Sala de Plástica, Lab. de Desenho Digital 1 e 2, coordenações COED/COAU.", "tipo": "info", "status": None, "contato": None},
    {"x": 22.0, "y": 68.0, "titulo": "📺 Auditório", "descricao": "Auditório principal do campus. Apresentações, palestras e eventos.", "tipo": "evento", "status": None, "contato": None},
    {"x": 49.0, "y": 80.0, "titulo": "👮 Guarita", "descricao": "Entrada principal e controle de acesso. Também abriga a Torre.", "tipo": "info", "status": None, "contato": None},
]

# ========================================================
# 🖼️ BUSCADOR DE IMAGENS
# ========================================================
EXTENSOES = ['.jpg', '.jpeg', '.png', '.webp', '.JPG', '.JPEG', '.PNG', '.WEBP']

def find_image(basename):
    for ext in EXTENSOES:
        filename = basename + ext
        path = os.path.join('static', 'img', filename)
        if os.path.exists(path):
            return 'img/' + filename
    return None

# ========================================================
# 🗄️ INICIALIZAÇÃO DO BANCO
# ========================================================
def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            senha TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id SERIAL PRIMARY KEY,
            titulo TEXT NOT NULL,
            data TEXT NOT NULL,
            hora TEXT,
            local TEXT,
            descricao TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS map_pins (
            id SERIAL PRIMARY KEY,
            x_percent REAL NOT NULL,
            y_percent REAL NOT NULL,
            titulo TEXT NOT NULL,
            descricao TEXT,
            tipo TEXT DEFAULT 'info',
            status TEXT,
            contato TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Migração idempotente: não provoca erro quando as colunas já existem.
    # Evita rollback da transação que também contém a criação das tabelas.
    cursor.execute("ALTER TABLE map_pins ADD COLUMN IF NOT EXISTS status TEXT")
    cursor.execute("ALTER TABLE map_pins ADD COLUMN IF NOT EXISTS contato TEXT")
    cursor.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS datas TEXT")
    cursor.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS dia_todo BOOLEAN DEFAULT FALSE")
    cursor.execute("ALTER TABLE events ADD COLUMN IF NOT EXISTS imagem TEXT")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS research_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            total_students INTEGER NOT NULL DEFAULT 86,
            average_hours REAL NOT NULL DEFAULT 12,
            classroom_counts TEXT NOT NULL DEFAULT '[5,9,18,54]',
            mental_counts TEXT NOT NULL DEFAULT '[6,17,63]',
            activity_counts TEXT NOT NULL DEFAULT '[20,17,14,18,17]',
            is_real BOOLEAN NOT NULL DEFAULT FALSE,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        INSERT INTO research_settings
            (id, total_students, average_hours, classroom_counts, mental_counts, activity_counts, is_real)
        VALUES (1, 86, 12, '[5,9,18,54]', '[6,17,63]', '[20,17,14,18,17]', FALSE)
        ON CONFLICT (id) DO NOTHING
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS quiz_responses (
            id BIGSERIAL PRIMARY KEY,
            answers JSONB NOT NULL,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tips (
            id SERIAL PRIMARY KEY,
            categoria TEXT NOT NULL,
            titulo TEXT NOT NULL,
            descricao TEXT,
            icone TEXT DEFAULT '💡',
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("UPDATE users SET is_admin = 0")
    for email in ADMIN_EMAILS:
        cursor.execute("UPDATE users SET is_admin = 1 WHERE email = %s", (email.lower(),))

    cursor.execute("SELECT COUNT(*) FROM map_pins")
    if cursor.fetchone()[0] == 0:
        for pin in DEFAULT_PINS:
            cursor.execute(
                "INSERT INTO map_pins (x_percent, y_percent, titulo, descricao, tipo, status, contato) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (pin['x'], pin['y'], pin['titulo'], pin['descricao'], pin['tipo'], pin.get('status'), pin.get('contato'))
            )

    conn.commit()
    cursor.close()
    conn.close()

# ========================================================
# 👤 HELPERS DE USUÁRIO
# ========================================================
def get_user_by_email(email):
    conn = get_db_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT id, nome, email, senha, is_admin FROM users WHERE email = %s", (email,))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    return user

def create_user(nome, email, senha_hash, is_admin=0):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT INTO users (nome, email, senha, is_admin) VALUES (%s, %s, %s, %s)",
            (nome, email, senha_hash, is_admin)
        )
        conn.commit()
        return True
    except psycopg2.IntegrityError:
        conn.rollback()
        return False
    finally:
        cursor.close()
        conn.close()

# ========================================================
# 🔒 DECORATORS
# ========================================================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Você precisa fazer login para acessar essa página.", "erro")
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Você precisa fazer login.", "erro")
            return redirect(url_for("login", next=request.path))
        if not session.get("is_admin"):
            flash("Acesso restrito a administradores.", "erro")
            return redirect(url_for("home"))
        return f(*args, **kwargs)
    return decorated_function

# ========================================================
# 🌐 CONTEXT PROCESSOR
# ========================================================
@app.context_processor
def inject_globals():
    return dict(
        current_user=session.get("user_nome"),
        current_is_admin=session.get("is_admin", 0),
        img_celular=find_image('celular'),
        img_dardo=find_image('dardo'),
        img_mapa=find_image('mapa'),
    )

# ========================================================
# 🔐 AUTENTICAÇÃO
# ========================================================
@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("home"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        user = get_user_by_email(email)
        if user and check_password_hash(user['senha'], senha):
            session["user_id"] = user['id']
            session["user_nome"] = user['nome']
            session["user_email"] = user['email']
            session["is_admin"] = user['is_admin']
            flash(f"Bem-vindo(a), {user['nome']}!", "sucesso")
            next_page = request.args.get("next") or url_for("home")
            return redirect(next_page)
        else:
            flash("E-mail ou senha inválidos.", "erro")

    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("home"))

    if request.method == "POST":
        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar = request.form.get("confirmar", "")

        if not nome or not email or not senha:
            flash("Preencha todos os campos.", "erro")
        elif senha != confirmar:
            flash("As senhas não coincidem.", "erro")
        elif len(senha) < 6:
            flash("A senha deve ter pelo menos 6 caracteres.", "erro")
        elif get_user_by_email(email):
            flash("Esse e-mail já está cadastrado.", "erro")
        else:
            is_admin = 1 if email in [e.lower() for e in ADMIN_EMAILS] else 0
            senha_hash = generate_password_hash(senha)
            if create_user(nome, email, senha_hash, is_admin):
                if is_admin:
                    flash("Conta de ADMINISTRADOR criada! Faça login para continuar.", "sucesso")
                else:
                    flash("Conta criada com sucesso! Faça login para continuar.", "sucesso")
                return redirect(url_for("login"))
            else:
                flash("Erro ao criar conta. Tente novamente.", "erro")

    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear()
    flash("Você saiu da sua conta.", "sucesso")
    return redirect(url_for("home"))

# ========================================================
# 📄 PÁGINAS PRINCIPAIS
# ========================================================
@app.route('/')
def home():
    return render_template('index.html')

@app.route('/admin')
@admin_required
def admin_dashboard():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    users_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM events")
    events_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM tips")
    tips_count = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM map_pins")
    pins_count = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    return render_template('admin.html', users_count=users_count, events_count=events_count,
                           tips_count=tips_count, pins_count=pins_count)

@app.route('/objetivos')
@login_required
def objetivos():
    return render_template('objetivos.html')

@app.route('/dados', methods=['GET', 'POST'])
@login_required
def dados():
    import json
    if request.method == 'POST':
        if not session.get('is_admin'):
            flash("Apenas administradores podem editar os dados.", "erro")
            return redirect(url_for('dados'))
        try:
            total = int(request.form.get('total_students', ''))
            hours = float(request.form.get('average_hours', '').replace(',', '.'))
            classroom = [int(x.strip()) for x in request.form.get('classroom_counts', '').split(',')]
            mental = [int(x.strip()) for x in request.form.get('mental_counts', '').split(',')]
            activities = [int(x.strip()) for x in request.form.get('activity_counts', '').split(',')]
            is_real = request.form.get('is_real') == 'on'
            if total < 1 or not 0 <= hours <= 24:
                raise ValueError("Informe um total positivo e uma média entre 0 e 24 horas.")
            if len(classroom) != 4 or len(mental) != 4 or len(activities) != 5:
                raise ValueError("Confira a quantidade de números em cada distribuição.")
            if any(n < 0 for n in classroom + mental + activities):
                raise ValueError("As quantidades não podem ser negativas.")
            if sum(classroom) != total or sum(mental) != total or sum(activities) != total:
                raise ValueError("Cada distribuição precisa somar exatamente o total de estudantes.")
            if is_real and request.form.get('confirm_real') != 'on':
                raise ValueError("Confirme que os números foram coletados de uma pesquisa real.")
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE research_settings
                SET total_students=%s, average_hours=%s, classroom_counts=%s,
                    mental_counts=%s, activity_counts=%s, is_real=%s,
                    updated_at=CURRENT_TIMESTAMP
                WHERE id=1
            """, (total, hours, json.dumps(classroom), json.dumps(mental), json.dumps(activities), is_real))
            conn.commit()
            cursor.close()
            conn.close()
            flash("Dados da pesquisa atualizados.", "sucesso")
        except ValueError as e:
            flash(str(e), "erro")
        except Exception:
            flash("Não foi possível salvar os dados. Verifique a conex?o com o banco.", "erro")
        return redirect(url_for('dados'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT total_students, average_hours, classroom_counts, mental_counts, activity_counts, is_real FROM research_settings WHERE id=1")
    row = cursor.fetchone()
    cursor.execute("SELECT answers FROM quiz_responses ORDER BY criado_em ASC")
    submissions = [r[0] for r in cursor.fetchall()]
    cursor.close()
    conn.close()
    research = {
        'total': row[0], 'hours': float(row[1]),
        'classroom': json.loads(row[2]), 'mental': ([json.loads(row[3])[0], json.loads(row[3])[1], json.loads(row[3])[2], 0] if len(json.loads(row[3])) == 3 else json.loads(row[3])),
        'activities': json.loads(row[4]), 'is_real': bool(row[5]),
        'morning': [0, 0, 0, 0], 'night': [0, 0, 0, 0], 'routine': [0, 0, 0, 0],
        'source': 'estimativa manual'
    }
    if submissions:
        hours_midpoints = [1.0, 3.0, 5.0, 7.5]
        hours_values = []
        classroom = [0, 0, 0, 0]
        mental = [0, 0, 0, 0]
        activities = [0, 0, 0, 0, 0]
        morning = [0, 0, 0, 0]
        night = [0, 0, 0, 0]
        routine = [0, 0, 0, 0]
        for answers in submissions:
            try:
                values = [int(answers['q'+str(i)]) for i in range(1, 8)]
                if not (0 <= values[0] < 4 and 0 <= values[1] < 4 and
                        0 <= values[2] < 4 and 0 <= values[3] < 4 and
                        0 <= values[4] < 4 and 0 <= values[5] < 4 and
                        0 <= values[6] < 5):
                    continue
                hours_values.append(hours_midpoints[values[0]])
                classroom[values[1]] += 1
                morning[values[2]] += 1
                night[values[3]] += 1
                routine[values[4]] += 1
                mental[values[5]] += 1
                activities[values[6]] += 1
            except (KeyError, TypeError, ValueError):
                continue
        n = len(hours_values)
        if n:
            research = {
                'total': n, 'hours': round(sum(hours_values) / n, 2),
                'classroom': classroom, 'mental': mental, 'activities': activities,
                'morning': morning, 'night': night, 'routine': routine,
                'is_real': True, 'source': 'respostas anônimas do quiz'
            }
    return render_template('dados.html', research=research)

@app.route('/sobre')
@login_required
def sobre():
    return render_template('sobre.html')

@app.route('/quiz')
@login_required
def quiz():
    return render_template('quiz.html')

@app.route('/quiz/responder', methods=['POST'])
@login_required
def save_quiz_response():
    data = request.get_json(silent=True) or {}
    answers = data.get('answers')
    if not isinstance(answers, dict) or set(answers.keys()) != {f'q{i}' for i in range(1, 8)}:
        return jsonify({'success': False, 'error': 'Respostas incompletas.'}), 400
    try:
        values = {f'q{i}': int(answers[f'q{i}']) for i in range(1, 8)}
    except (TypeError, ValueError):
        return jsonify({'success': False, 'error': 'Respostas inválidas.'}), 400
    limits = {'q1': 4, 'q2': 4, 'q3': 4, 'q4': 4, 'q5': 4, 'q6': 4, 'q7': 5}
    if any(values[k] < 0 or values[k] >= limits[k] for k in limits):
        return jsonify({'success': False, 'error': 'Uma ou mais opções são inválidas.'}), 400
    import json
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("INSERT INTO quiz_responses (answers) VALUES (%s::jsonb)", (json.dumps(values),))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({'success': True})

# ========================================================
# 💡 DICAS
# ========================================================
@app.route('/dicas', methods=['GET', 'POST'])
@login_required
def dicas():
    if request.method == 'POST':
        if not session.get('is_admin'):
            flash("Apenas administradores podem criar dicas.", "erro")
            return redirect(url_for('dicas'))

        categoria = request.form.get('categoria', '').strip()
        titulo = request.form.get('titulo', '').strip()
        descricao = request.form.get('descricao', '').strip()
        icone = request.form.get('icone', '💡').strip() or '💡'

        if not titulo or not categoria:
            flash("Categoria e título são obrigatórios.", "erro")
        else:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO tips (categoria, titulo, descricao, icone) VALUES (%s, %s, %s, %s)",
                (categoria, titulo, descricao, icone)
            )
            conn.commit()
            cursor.close()
            conn.close()
            flash("Dica publicada com sucesso!", "sucesso")
        return redirect(url_for('dicas'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, categoria, titulo, descricao, icone FROM tips ORDER BY categoria ASC, id DESC")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    tips = [{
        'id': r[0], 'categoria': r[1], 'titulo': r[2],
        'descricao': r[3] or '', 'icone': r[4] or '💡'
    } for r in rows]

    return render_template('dicas.html', tips=tips)

@app.route('/dicas/delete/<int:tip_id>', methods=['POST'])
@admin_required
def delete_tip(tip_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM tips WHERE id = %s", (tip_id,))
    conn.commit()
    cursor.close()
    conn.close()
    flash("Dica removida.", "sucesso")
    return redirect(url_for('dicas'))

# ========================================================
# 📅 EVENTOS
# ========================================================
@app.route('/evento', methods=['GET', 'POST'])
@login_required
def evento():
    if request.method == 'POST':
        if not session.get('is_admin'):
            flash("Apenas administradores podem criar eventos.", "erro")
            return redirect(url_for('evento'))

        titulo = request.form.get('titulo', '').strip()
        datas = sorted(set(d.strip() for d in request.form.getlist('datas') if d.strip()))
        # Compatibilidade com formulários antigos.
        if not datas and request.form.get('data', '').strip():
            datas = [request.form.get('data').strip()]
        hora = request.form.get('hora', '').strip()
        dia_todo = request.form.get('dia_todo') == 'on'
        local = request.form.get('local', '').strip()
        descricao = request.form.get('descricao', '').strip()
        imagem = request.files.get('imagem')
        imagem_data = None
        if imagem and imagem.filename:
            extensao = os.path.splitext(imagem.filename)[1].lower()
            tipos_permitidos = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
            if extensao not in tipos_permitidos or imagem.mimetype != tipos_permitidos[extensao]:
                flash("Imagem inválida. Envie JPG, PNG ou WebP.", "erro")
                return redirect(url_for('evento'))
            conteudo = imagem.read(4 * 1024 * 1024 + 1)
            if len(conteudo) > 4 * 1024 * 1024:
                flash("A imagem deve ter no máximo 4 MB.", "erro")
                return redirect(url_for('evento'))
            if not conteudo:
                flash("O arquivo de imagem está vazio.", "erro")
                return redirect(url_for('evento'))
            imagem_data = "data:" + tipos_permitidos[extensao] + ";base64," + base64.b64encode(conteudo).decode("ascii")

        datas_validas = []
        for valor in datas:
            try:
                datas_validas.append(datetime.strptime(valor, '%Y-%m-%d').strftime('%Y-%m-%d'))
            except ValueError:
                pass

        if not titulo or not datas_validas:
            flash("Informe o título e pelo menos uma data válida.", "erro")
        else:
            import json
            hora = '' if dia_todo else hora
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO events (titulo, data, hora, local, descricao, datas, dia_todo, imagem) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (titulo, datas_validas[0], hora, local, descricao, json.dumps(datas_validas), dia_todo, imagem_data)
            )
            conn.commit()
            cursor.close()
            conn.close()
            flash("Evento publicado com sucesso!", "sucesso")
        return redirect(url_for('evento'))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, titulo, data, hora, local, descricao, datas, dia_todo, imagem FROM events ORDER BY data ASC")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    meses = ['JAN', 'FEV', 'MAR', 'ABR', 'MAI', 'JUN', 'JUL', 'AGO', 'SET', 'OUT', 'NOV', 'DEZ']
    events = []
    for r in rows:
        import json
        try:
            event_dates = json.loads(r[6]) if r[6] else [r[2]]
            if not isinstance(event_dates, list) or not event_dates:
                event_dates = [r[2]]
        except (ValueError, TypeError):
            event_dates = [r[2]]
        formatted_dates = []
        for value in event_dates:
            try:
                formatted_dates.append(datetime.strptime(value, '%Y-%m-%d').strftime('%d/%m/%Y'))
            except (ValueError, TypeError):
                formatted_dates.append(str(value))
        try:
            dt = datetime.strptime(event_dates[0], '%Y-%m-%d')
            dia, mes = dt.strftime('%d'), meses[dt.month - 1]
        except (ValueError, TypeError):
            dia, mes = '?', '???'
        events.append({
            'id': r[0], 'titulo': r[1], 'data': ', '.join(formatted_dates),
            'dia': dia, 'mes': mes, 'hora': r[3] or '',
            'dia_todo': bool(r[7]), 'local': r[4] or '', 'descricao': r[5] or '',
            'imagem': r[8] or ''
        })

    return render_template('evento.html', events=events)

@app.route('/evento/delete/<int:event_id>', methods=['POST'])
@admin_required
def delete_event(event_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM events WHERE id = %s", (event_id,))
    conn.commit()
    cursor.close()
    conn.close()
    flash("Evento removido.", "sucesso")
    return redirect(url_for('evento'))

# ========================================================
# 🗺️ MAPA
# ========================================================
@app.route('/mapa')
@login_required
def mapa():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, x_percent, y_percent, titulo, descricao, tipo, status, contato FROM map_pins")
    rows = cursor.fetchall()
    cursor.close()
    conn.close()

    pins = [{
        'id': r[0], 'x_percent': r[1], 'y_percent': r[2],
        'titulo': r[3], 'descricao': r[4] or '', 'tipo': r[5] or 'info',
        'status': r[6] or '', 'contato': r[7] or ''
    } for r in rows]

    return render_template('mapa.html', pins=pins)

@app.route('/mapa/pin', methods=['POST'])
@admin_required
def create_pin():
    data = request.get_json() or {}
    try:
        x = float(data.get('x'))
        y = float(data.get('y'))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Posição inválida"}), 400

    titulo = (data.get('titulo') or '').strip()
    descricao = (data.get('descricao') or '').strip()
    tipo = data.get('tipo', 'info')
    status = (data.get('status') or '').strip() or None
    contato = (data.get('contato') or '').strip() or None

    if not titulo:
        return jsonify({"success": False, "error": "Título obrigatório"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO map_pins (x_percent, y_percent, titulo, descricao, tipo, status, contato) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
        (x, y, titulo, descricao, tipo, status, contato)
    )
    new_id = cursor.fetchone()[0]
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({"success": True, "id": new_id})

@app.route('/mapa/pin/move/<int:pin_id>', methods=['POST'])
@admin_required
def move_pin(pin_id):
    data = request.get_json() or {}
    try:
        x = float(data.get('x'))
        y = float(data.get('y'))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "Posição inválida"}), 400

    x = max(0, min(100, x))
    y = max(0, min(100, y))

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE map_pins SET x_percent = %s, y_percent = %s WHERE id = %s",
        (x, y, pin_id)
    )
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({"success": True})

@app.route('/mapa/pin/update/<int:pin_id>', methods=['POST'])
@admin_required
def update_pin(pin_id):
    data = request.get_json() or {}
    titulo = (data.get('titulo') or '').strip()
    descricao = (data.get('descricao') or '').strip()
    tipo = data.get('tipo', 'info')
    status = (data.get('status') or '').strip() or None
    contato = (data.get('contato') or '').strip() or None

    if not titulo:
        return jsonify({"success": False, "error": "Título obrigatório"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE map_pins SET titulo = %s, descricao = %s, tipo = %s, status = %s, contato = %s WHERE id = %s",
        (titulo, descricao, tipo, status, contato, pin_id)
    )
    conn.commit()
    cursor.close()
    conn.close()

    return jsonify({"success": True})

@app.route('/mapa/pin/delete/<int:pin_id>', methods=['POST'])
@admin_required
def delete_pin(pin_id):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM map_pins WHERE id = %s", (pin_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return jsonify({"success": True})

# ========================================================
# 🚀 INICIALIZAÇÃO
# ========================================================
with app.app_context():
    try:
        init_db()
    except Exception as e:
        print(f"Erro ao inicializar banco: {e}")

if __name__ == '__main__':
    app.run(debug=True)