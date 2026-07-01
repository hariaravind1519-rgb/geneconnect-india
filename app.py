from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
from sqlalchemy import func
from functools import wraps
import os
import json

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'geneconnect-dev-secret-2024')
database_url = os.environ.get('DATABASE_URL', 'sqlite:///geneconnect.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Please log in to access this portal.'
login_manager.login_message_category = 'info'


# ─────────────────────── MODELS ───────────────────────

class User(UserMixin, db.Model):
    id           = db.Column(db.Integer, primary_key=True)
    email        = db.Column(db.String(120), unique=True, nullable=False)
    name         = db.Column(db.String(100), nullable=False)
    password_hash= db.Column(db.String(200), nullable=False)
    role         = db.Column(db.String(20), nullable=False)   # patient | researcher | government | ngo | doctor
    state        = db.Column(db.String(50))
    language     = db.Column(db.String(30), default='English')
    organization = db.Column(db.String(100))
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    symptom_reports = db.relationship('SymptomReport', backref='patient', lazy=True,
                                      foreign_keys='SymptomReport.patient_id')
    community_posts = db.relationship('CommunityPost', backref='author', lazy=True)


class SymptomReport(db.Model):
    id                = db.Column(db.Integer, primary_key=True)
    patient_id        = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    symptoms          = db.Column(db.Text, nullable=False)
    severity          = db.Column(db.Integer, nullable=False)   # 1-10
    duration          = db.Column(db.String(100))
    suspected_condition = db.Column(db.String(200))
    share_anonymously = db.Column(db.Boolean, default=False)
    state             = db.Column(db.String(50))
    age_at_report     = db.Column(db.Integer)
    sex               = db.Column(db.String(20))
    created_at        = db.Column(db.DateTime, default=datetime.utcnow)


class CommunityPost(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title      = db.Column(db.String(200), nullable=False)
    content    = db.Column(db.Text, nullable=False)
    anonymous  = db.Column(db.Boolean, default=False)
    replies    = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Research(db.Model):
    id               = db.Column(db.Integer, primary_key=True)
    researcher_id    = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title            = db.Column(db.String(200), nullable=False)
    description      = db.Column(db.Text)
    funding_goal     = db.Column(db.Float, default=0)
    funding_raised   = db.Column(db.Float, default=0)
    patient_slots    = db.Column(db.Integer, default=0)
    patient_enrolled = db.Column(db.Integer, default=0)
    status           = db.Column(db.String(50), default='active')
    created_at       = db.Column(db.DateTime, default=datetime.utcnow)

    fundings   = db.relationship('Funding', backref='research', lazy=True)
    researcher = db.relationship('User', backref='research_projects', foreign_keys=[researcher_id])


class Funding(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    ngo_id      = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    research_id = db.Column(db.Integer, db.ForeignKey('research.id'), nullable=False)
    amount      = db.Column(db.Float, nullable=False)
    message     = db.Column(db.Text)
    created_at  = db.Column(db.DateTime, default=datetime.utcnow)

    funder = db.relationship('User', foreign_keys=[ngo_id])


class Policy(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    gov_id     = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title      = db.Column(db.String(200), nullable=False)
    content    = db.Column(db.Text)
    status     = db.Column(db.String(50), default='draft')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class FlaggedCase(db.Model):
    id                  = db.Column(db.Integer, primary_key=True)
    doctor_id           = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    age_range           = db.Column(db.String(50))
    sex                 = db.Column(db.String(20))
    symptoms            = db.Column(db.Text)
    suspected_condition = db.Column(db.String(200))
    investigations      = db.Column(db.Text)
    referral_needed     = db.Column(db.Boolean, default=False)
    notes               = db.Column(db.Text)
    state               = db.Column(db.String(50))
    created_at          = db.Column(db.DateTime, default=datetime.utcnow)

    doctor = db.relationship('User', foreign_keys=[doctor_id])


# ─────────────────────── HELPERS ───────────────────────

STATE_CODES = {
    'Andhra Pradesh': 'AP', 'Arunachal Pradesh': 'AR', 'Assam': 'AS',
    'Bihar': 'BR', 'Chhattisgarh': 'CG', 'Goa': 'GA', 'Gujarat': 'GJ',
    'Haryana': 'HR', 'Himachal Pradesh': 'HP', 'Jharkhand': 'JH',
    'Karnataka': 'KA', 'Kerala': 'KL', 'Madhya Pradesh': 'MP',
    'Maharashtra': 'MH', 'Manipur': 'MN', 'Meghalaya': 'ML',
    'Mizoram': 'MZ', 'Nagaland': 'NL', 'Odisha': 'OD', 'Punjab': 'PB',
    'Rajasthan': 'RJ', 'Sikkim': 'SK', 'Tamil Nadu': 'TN',
    'Telangana': 'TS', 'Tripura': 'TR', 'Uttar Pradesh': 'UP',
    'Uttarakhand': 'UK', 'West Bengal': 'WB', 'Delhi': 'DL',
}

INDIAN_STATES = sorted(STATE_CODES.keys())


def anon_id(report):
    """Derive a stable anonymous ID like 'TN-4731' from state + report id."""
    code = STATE_CODES.get(report.state or '', 'IN')
    num  = (report.id * 1847 + 3001) % 9000 + 1000
    return f"{code}-{num}"


SPECIALISTS = [
    {'name': 'Dr. Priya Nair',       'specialty': 'Medical Genetics',       'hospital': 'AIIMS New Delhi',           'state': 'Delhi',          'contact': '011-2659-0000',  'email': 'genetics@aiims.edu'},
    {'name': 'Dr. Suresh Babu',      'specialty': 'Clinical Genomics',      'hospital': 'CMC Vellore',               'state': 'Tamil Nadu',     'contact': '0416-228-1000',  'email': 'genomics@cmcvellore.ac.in'},
    {'name': 'Dr. Ananya Krishnan',  'specialty': 'Rare Genetic Disorders', 'hospital': 'Amrita Institute',          'state': 'Kerala',         'contact': '0484-285-8000',  'email': 'rare@aims.amrita.edu'},
    {'name': 'Dr. Vikram Mehta',     'specialty': 'Haematological Genetics','hospital': 'Tata Memorial Centre',      'state': 'Maharashtra',    'contact': '022-2417-7000',  'email': 'haematogen@tmc.gov.in'},
    {'name': 'Dr. Deepa Rao',        'specialty': 'Paediatric Genetics',    'hospital': 'Manipal Hospital',          'state': 'Karnataka',      'contact': '080-2222-4466',  'email': 'paed.gen@manipal.edu'},
    {'name': 'Dr. Arun Gupta',       'specialty': 'Neurogenetics',          'hospital': 'SGPGI Lucknow',             'state': 'Uttar Pradesh',  'contact': '0522-249-5600',  'email': 'neuro.gen@sgpgi.ac.in'},
    {'name': 'Dr. Sunita Patel',     'specialty': 'Metabolic Genetics',     'hospital': 'GCRI Ahmedabad',            'state': 'Gujarat',        'contact': '079-2657-0281',  'email': 'metabolic@gcri.org.in'},
    {'name': 'Dr. Ramesh Chandra',   'specialty': 'Oncogenetics',           'hospital': 'Kidwai Memorial Institute', 'state': 'Karnataka',      'contact': '080-2659-4000',  'email': 'onco.gen@kidwai.gov.in'},
]

DIAGNOSTIC_RULES = [
    (['fatigue', 'anaemia', 'anemia', 'pallor', 'jaundice', 'haemolysis', 'hemolysis'],
     'Consider G6PD Deficiency — prevalent in South Indian and coastal populations. '
     'Order: G6PD enzyme assay (avoid testing during acute crisis), CBC with reticulocyte count, LFT, Coombs test.'),
    (['thalassaemia', 'thalassemia', 'transfusion', 'splenomegaly', 'anaemia', 'anemia'],
     'Consider Beta-Thalassaemia — high prevalence in Gujarati, Sindhi, and Bengali communities. '
     'Order: HPLC (gold standard), CBC with peripheral smear, serum ferritin, LFT.'),
    (['muscular', 'dystrophy', 'weakness', 'muscle', 'motor', 'calf', 'gower'],
     'Consider Duchenne/Becker Muscular Dystrophy. '
     'Order: Serum CK (markedly elevated in DMD), EMG, muscle biopsy, DMD gene deletion/duplication MLPA panel.'),
    (['sickle', 'crisis', 'vaso-occlusive', 'hand-foot', 'dactylitis'],
     'Consider Sickle Cell Disease — high prevalence in tribal belts of Odisha, Chhattisgarh, Maharashtra. '
     'Order: HPLC, sickling test, CBC. Enrol in government Sickle Cell Mission if eligible.'),
    (['developmental', 'delay', 'intellectual', 'disability', 'learning', 'autism', 'dysmorphic'],
     'Consider chromosomal disorder or IEM (Inborn Error of Metabolism). '
     'Order: Karyotype, chromosomal microarray (CMA), metabolic screen (tandem MS/MS), thyroid function.'),
    (['breast', 'cancer', 'ovarian', 'familial', 'hereditary', 'brca'],
     'Consider Hereditary Breast and Ovarian Cancer (BRCA1/2). '
     'Order: Comprehensive hereditary cancer panel, detailed 3-generation pedigree, refer to genetic counselling.'),
    (['phenylketonuria', 'pku', 'phenylalanine', 'newborn', 'neonatal', 'screening'],
     'Consider Phenylketonuria or other amino acid disorder. '
     'Order: Plasma amino acids (LC-MS/MS), urine organic acids, PAH gene panel.'),
]


def get_diagnostic_suggestions(symptoms_text, suspected_condition):
    combined = ((symptoms_text or '') + ' ' + (suspected_condition or '')).lower()
    suggestions = []
    for keywords, suggestion in DIAGNOSTIC_RULES:
        if any(kw in combined for kw in keywords):
            suggestions.append(suggestion)
    if not suggestions:
        suggestions.append(
            'No specific single-gene disorder pattern detected from current data. '
            'Consider broad metabolic and chromosomal screening. '
            'Referral to a genetic counsellor is recommended for unexplained presentations.'
        )
    return suggestions[:3]


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if current_user.role not in roles:
                flash('Access denied — wrong portal for your role.', 'error')
                return redirect(url_for(f'{current_user.role}_dashboard'))
            return f(*args, **kwargs)
        return decorated
    return decorator


# ─────────────────────── AUTH ROUTES ───────────────────────

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for(f'{current_user.role}_dashboard'))
    if request.method == 'POST':
        email    = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user     = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            login_user(user)
            next_page = request.args.get('next')
            return redirect(next_page or url_for(f'{user.role}_dashboard'))
        flash('Invalid email or password.', 'error')
    return render_template('auth/login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name         = request.form.get('name', '').strip()
        email        = request.form.get('email', '').strip().lower()
        password     = request.form.get('password', '')
        role         = request.form.get('role', 'patient')
        state        = request.form.get('state', '')
        organization = request.form.get('organization', '')
        if not all([name, email, password, role]):
            flash('Please fill in all required fields.', 'error')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('An account with that email already exists.', 'error')
            return redirect(url_for('register'))
        user = User(
            name=name, email=email,
            password_hash=generate_password_hash(password),
            role=role, state=state, organization=organization
        )
        db.session.add(user)
        db.session.commit()
        login_user(user)
        flash(f'Welcome to GeneConnect India, {name}!', 'success')
        return redirect(url_for(f'{role}_dashboard'))
    return render_template('auth/register.html', states=INDIAN_STATES)


# ─────────────────────── PATIENT ───────────────────────

@app.route('/patient/dashboard')
@login_required
@role_required('patient')
def patient_dashboard():
    reports = (SymptomReport.query
               .filter_by(patient_id=current_user.id)
               .order_by(SymptomReport.created_at.desc())
               .limit(5).all())
    posts   = (CommunityPost.query
               .order_by(CommunityPost.created_at.desc())
               .limit(4).all())
    shared_count = SymptomReport.query.filter_by(
        patient_id=current_user.id, share_anonymously=True).count()
    return render_template('patient/dashboard.html',
                           reports=reports, posts=posts, shared_count=shared_count)


@app.route('/patient/symptoms', methods=['GET', 'POST'])
@login_required
@role_required('patient')
def patient_symptoms():
    if request.method == 'POST':
        age_val = request.form.get('age', '').strip()
        report  = SymptomReport(
            patient_id          = current_user.id,
            symptoms            = request.form.get('symptoms', ''),
            severity            = int(request.form.get('severity', 5)),
            duration            = request.form.get('duration', ''),
            suspected_condition = request.form.get('suspected_condition', ''),
            share_anonymously   = bool(request.form.get('share_anonymously')),
            state               = current_user.state or request.form.get('state', ''),
            age_at_report       = int(age_val) if age_val.isdigit() else None,
            sex                 = request.form.get('sex', ''),
        )
        db.session.add(report)
        db.session.commit()
        flash('Symptom report submitted.', 'success')
        return redirect(url_for('patient_symptoms'))
    reports = (SymptomReport.query
               .filter_by(patient_id=current_user.id)
               .order_by(SymptomReport.created_at.desc()).all())
    return render_template('patient/symptoms.html', reports=reports, states=INDIAN_STATES)


@app.route('/patient/forum', methods=['GET', 'POST'])
@login_required
@role_required('patient')
def patient_forum():
    if request.method == 'POST':
        post = CommunityPost(
            patient_id = current_user.id,
            title      = request.form.get('title', ''),
            content    = request.form.get('content', ''),
            anonymous  = bool(request.form.get('anonymous')),
        )
        db.session.add(post)
        db.session.commit()
        flash('Post published to the community.', 'success')
        return redirect(url_for('patient_forum'))
    posts = CommunityPost.query.order_by(CommunityPost.created_at.desc()).all()
    return render_template('patient/forum.html', posts=posts)


@app.route('/patient/resources')
@login_required
@role_required('patient')
def patient_resources():
    resources = [
        {'title': 'Understanding Your Genetic Report',         'type': 'Guide',      'lang': 'EN / HI / TA',      'tag': 'General'},
        {'title': 'Thalassaemia — A Family Guide',             'type': 'Brochure',   'lang': 'EN / GU / MR',      'tag': 'Thalassaemia'},
        {'title': 'G6PD Deficiency — Foods & Drugs to Avoid', 'type': 'Checklist',  'lang': 'EN / TA / TE',      'tag': 'G6PD'},
        {'title': 'Sickle Cell Disease — Living Well',        'type': 'Booklet',    'lang': 'EN / OD / HI',      'tag': 'Sickle Cell'},
        {'title': 'PMJAY Genetic Testing Coverage 2024',      'type': 'Policy',     'lang': 'EN',                'tag': 'Insurance'},
        {'title': 'Rare Disease India — Patient Support Network', 'type': 'Resource','lang': 'EN',              'tag': 'Rare Diseases'},
        {'title': 'Genetic Counselling Centres — Directory',  'type': 'Directory',  'lang': 'EN',                'tag': 'Services'},
        {'title': 'ICMR Guidelines for Genetic Testing',      'type': 'Guideline',  'lang': 'EN',                'tag': 'Clinical'},
        {'title': 'Newborn Screening — What to Expect',       'type': 'Guide',      'lang': 'EN / HI / KN / TA', 'tag': 'Newborn'},
        {'title': 'Hereditary Cancer — Know Your Risk',       'type': 'Brochure',   'lang': 'EN / HI',           'tag': 'Cancer'},
    ]
    return render_template('patient/resources.html', resources=resources)


# ─────────────────────── RESEARCHER ───────────────────────

@app.route('/researcher/dashboard')
@login_required
@role_required('researcher')
def researcher_dashboard():
    total_shared  = SymptomReport.query.filter_by(share_anonymously=True).count()
    my_projects   = Research.query.filter_by(researcher_id=current_user.id).count()
    total_funding = (db.session.query(func.sum(Funding.amount))
                     .join(Research)
                     .filter(Research.researcher_id == current_user.id)
                     .scalar() or 0)
    recent_cases  = (SymptomReport.query
                     .filter_by(share_anonymously=True)
                     .order_by(SymptomReport.created_at.desc())
                     .limit(5).all())
    projects      = (Research.query
                     .filter_by(researcher_id=current_user.id)
                     .order_by(Research.created_at.desc()).all())
    return render_template('researcher/dashboard.html',
                           total_shared=total_shared, my_projects=my_projects,
                           total_funding=total_funding, recent_cases=recent_cases,
                           projects=projects, anon_id=anon_id)


@app.route('/researcher/cases')
@login_required
@role_required('researcher')
def researcher_cases():
    page             = request.args.get('page', 1, type=int)
    condition_filter = request.args.get('condition', '')
    state_filter     = request.args.get('state', '')

    query = SymptomReport.query.filter_by(share_anonymously=True)
    if condition_filter:
        query = query.filter(SymptomReport.suspected_condition.ilike(f'%{condition_filter}%'))
    if state_filter:
        query = query.filter_by(state=state_filter)
    cases = query.order_by(SymptomReport.created_at.desc()).paginate(page=page, per_page=15)

    states = sorted(set(
        r[0] for r in db.session.query(SymptomReport.state)
        .filter(SymptomReport.share_anonymously == True, SymptomReport.state != None).all()
        if r[0]
    ))
    conditions = sorted(set(
        r[0] for r in db.session.query(SymptomReport.suspected_condition)
        .filter(SymptomReport.share_anonymously == True,
                SymptomReport.suspected_condition != None,
                SymptomReport.suspected_condition != '').all()
        if r[0]
    ))
    return render_template('researcher/cases.html',
                           cases=cases, anon_id=anon_id, states=states,
                           conditions=conditions, condition_filter=condition_filter,
                           state_filter=state_filter)


@app.route('/researcher/projects', methods=['GET', 'POST'])
@login_required
@role_required('researcher')
def researcher_projects():
    if request.method == 'POST':
        project = Research(
            researcher_id = current_user.id,
            title         = request.form.get('title', ''),
            description   = request.form.get('description', ''),
            funding_goal  = float(request.form.get('funding_goal', 0) or 0),
            patient_slots = int(request.form.get('patient_slots', 0) or 0),
        )
        db.session.add(project)
        db.session.commit()
        flash('Research project published successfully.', 'success')
        return redirect(url_for('researcher_projects'))
    projects = Research.query.order_by(Research.created_at.desc()).all()
    return render_template('researcher/projects.html', projects=projects)


# ─────────────────────── GOVERNMENT ───────────────────────

@app.route('/government/dashboard', methods=['GET', 'POST'])
@login_required
@role_required('government')
def government_dashboard():
    if request.method == 'POST':
        policy = Policy(
            gov_id  = current_user.id,
            title   = request.form.get('title', ''),
            content = request.form.get('content', ''),
            status  = request.form.get('status', 'draft'),
        )
        db.session.add(policy)
        db.session.commit()
        flash('Policy saved successfully.', 'success')
        return redirect(url_for('government_dashboard'))

    # Chart data — live GROUP BY from DB
    condition_rows = (db.session.query(
        SymptomReport.suspected_condition,
        func.count(SymptomReport.id).label('cnt')
    ).filter(
        SymptomReport.share_anonymously == True,
        SymptomReport.suspected_condition != None,
        SymptomReport.suspected_condition != ''
    ).group_by(SymptomReport.suspected_condition)
     .order_by(func.count(SymptomReport.id).desc()).all())

    chart_labels = [r[0] for r in condition_rows]
    chart_values = [r[1] for r in condition_rows]

    # State distribution
    state_rows = (db.session.query(
        SymptomReport.state,
        func.count(SymptomReport.id).label('cnt')
    ).filter(
        SymptomReport.share_anonymously == True,
        SymptomReport.state != None,
        SymptomReport.state != ''
    ).group_by(SymptomReport.state)
     .order_by(func.count(SymptomReport.id).desc()).all())

    max_state       = max((r[1] for r in state_rows), default=1)
    total_patients  = SymptomReport.query.filter_by(share_anonymously=True).count()
    total_projects  = Research.query.count()
    active_projects = Research.query.filter_by(status='active').count()
    total_funding   = db.session.query(func.sum(Funding.amount)).scalar() or 0
    policies        = Policy.query.order_by(Policy.created_at.desc()).all()

    return render_template('government/dashboard.html',
                           chart_labels=chart_labels,
                           chart_values=chart_values,
                           state_rows=state_rows,
                           max_state=max_state,
                           total_patients=total_patients,
                           total_projects=total_projects,
                           active_projects=active_projects,
                           total_funding=total_funding,
                           policies=policies)


# ─────────────────────── NGO ───────────────────────

@app.route('/ngo/dashboard')
@login_required
@role_required('ngo')
def ngo_dashboard():
    my_fundings     = (Funding.query
                       .filter_by(ngo_id=current_user.id)
                       .order_by(Funding.created_at.desc()).all())
    total_funded    = sum(f.amount for f in my_fundings)
    projects_funded = len(set(f.research_id for f in my_fundings))
    funded_ids      = list(set(f.research_id for f in my_fundings))
    funded_projects = Research.query.filter(Research.id.in_(funded_ids)).all() if funded_ids else []
    return render_template('ngo/dashboard.html',
                           my_fundings=my_fundings, total_funded=total_funded,
                           projects_funded=projects_funded, funded_projects=funded_projects)


@app.route('/ngo/projects', methods=['GET', 'POST'])
@login_required
@role_required('ngo')
def ngo_projects():
    if request.method == 'POST':
        research_id = int(request.form.get('research_id'))
        amount      = float(request.form.get('amount', 0) or 0)
        message     = request.form.get('message', '')
        if amount <= 0:
            flash('Please enter a valid funding amount.', 'error')
            return redirect(url_for('ngo_projects'))
        project = db.session.get(Research, research_id)
        if not project:
            abort(404)
        funding = Funding(ngo_id=current_user.id, research_id=research_id,
                          amount=amount, message=message)
        project.funding_raised += amount
        db.session.add(funding)
        db.session.commit()
        flash(f'Successfully funded ₹{amount:,.0f} to "{project.title}". Impact registered.', 'success')
        return redirect(url_for('ngo_projects'))
    projects = (Research.query
                .filter_by(status='active')
                .order_by(Research.created_at.desc()).all())
    return render_template('ngo/projects.html', projects=projects)


# ─────────────────────── DOCTOR ───────────────────────

@app.route('/doctor/dashboard')
@login_required
@role_required('doctor')
def doctor_dashboard():
    my_cases    = (FlaggedCase.query
                   .filter_by(doctor_id=current_user.id)
                   .order_by(FlaggedCase.created_at.desc()).all())
    all_cases   = (FlaggedCase.query
                   .order_by(FlaggedCase.created_at.desc())
                   .limit(8).all())
    for case in all_cases:
        case.suggestions = get_diagnostic_suggestions(case.symptoms, case.suspected_condition)

    total_flagged   = FlaggedCase.query.count()
    referral_needed = FlaggedCase.query.filter_by(referral_needed=True).count()
    return render_template('doctor/dashboard.html',
                           my_cases=my_cases, all_cases=all_cases,
                           total_flagged=total_flagged, referral_needed=referral_needed)


@app.route('/doctor/flag', methods=['GET', 'POST'])
@login_required
@role_required('doctor')
def doctor_flag():
    if request.method == 'POST':
        case = FlaggedCase(
            doctor_id           = current_user.id,
            age_range           = request.form.get('age_range', ''),
            sex                 = request.form.get('sex', ''),
            symptoms            = request.form.get('symptoms', ''),
            suspected_condition = request.form.get('suspected_condition', ''),
            investigations      = request.form.get('investigations', ''),
            referral_needed     = bool(request.form.get('referral_needed')),
            notes               = request.form.get('notes', ''),
            state               = current_user.state or '',
        )
        db.session.add(case)
        db.session.commit()
        flash('Case flagged and added to national registry.', 'success')
        return redirect(url_for('doctor_dashboard'))
    return render_template('doctor/flag.html', states=INDIAN_STATES)


@app.route('/doctor/directory')
@login_required
@role_required('doctor')
def doctor_directory():
    state_filter     = request.args.get('state', '')
    specialty_filter = request.args.get('specialty', '')
    filtered         = SPECIALISTS
    if state_filter:
        filtered = [s for s in filtered if s['state'] == state_filter]
    if specialty_filter:
        filtered = [s for s in filtered if specialty_filter.lower() in s['specialty'].lower()]
    states      = sorted(set(s['state']     for s in SPECIALISTS))
    specialties = sorted(set(s['specialty'] for s in SPECIALISTS))
    return render_template('doctor/directory.html',
                           specialists=filtered, states=states, specialties=specialties,
                           state_filter=state_filter, specialty_filter=specialty_filter)


# ─────────────────────── SEED DATA ───────────────────────

def seed_database():
    if User.query.first():
        return  # Already seeded

    pw = generate_password_hash('demo1234')

    users = [
        User(name='Meera Rajan',       email='patient@demo.com',    password_hash=pw, role='patient',     state='Tamil Nadu',  language='Tamil'),
        User(name='Dr. Arjun Bose',    email='researcher@demo.com', password_hash=pw, role='researcher',  state='West Bengal', organization='NIBMG Kalyani'),
        User(name='Anita Sharma IAS',  email='government@demo.com', password_hash=pw, role='government',  state='Delhi',       organization='Ministry of Health & FW'),
        User(name='Sita Foundation',   email='ngo@demo.com',        password_hash=pw, role='ngo',                              organization='Sita Genetic Welfare Foundation'),
        User(name='Dr. Kavya Menon',   email='doctor@demo.com',     password_hash=pw, role='doctor',      state='Kerala',      organization='Amrita Institute of Medical Sciences'),
    ]
    db.session.add_all(users)
    db.session.flush()

    patient    = users[0]
    researcher = users[1]
    ngo_user   = users[3]
    doctor     = users[4]
    gov_user   = users[2]

    reports = [
        SymptomReport(patient_id=patient.id, symptoms='Chronic fatigue, pallor, mild jaundice, shortness of breath on exertion, dark urine after infection',
                      severity=7, duration='3 months', suspected_condition='G6PD Deficiency',
                      share_anonymously=True, state='Tamil Nadu', age_at_report=28, sex='Male'),
        SymptomReport(patient_id=patient.id, symptoms='Progressive proximal muscle weakness, difficulty climbing stairs, calf pseudohypertrophy, Gower sign positive',
                      severity=8, duration='1 year', suspected_condition='Duchenne Muscular Dystrophy',
                      share_anonymously=True, state='Maharashtra', age_at_report=8, sex='Male'),
        SymptomReport(patient_id=patient.id, symptoms='Recurrent painful vaso-occlusive crises, swollen hands and feet, frequent infections, jaundice',
                      severity=9, duration='Lifelong', suspected_condition='Sickle Cell Disease',
                      share_anonymously=True, state='Odisha', age_at_report=15, sex='Female'),
        SymptomReport(patient_id=patient.id, symptoms='Severe pallor, massive splenomegaly, growth retardation, frontal bossing, bone deformities',
                      severity=8, duration='Since birth', suspected_condition='Beta-Thalassaemia Major',
                      share_anonymously=True, state='Gujarat', age_at_report=6, sex='Female'),
        SymptomReport(patient_id=patient.id, symptoms='Intellectual disability, facial dysmorphism, upslanting palpebral fissures, simian crease, VSD',
                      severity=6, duration='Lifelong', suspected_condition='Down Syndrome',
                      share_anonymously=True, state='Karnataka', age_at_report=3, sex='Male'),
        SymptomReport(patient_id=patient.id, symptoms='Intermittent haemolysis after eating fava beans, jaundice, dark urine, pallor',
                      severity=6, duration='Episodic', suspected_condition='G6PD Deficiency',
                      share_anonymously=True, state='Kerala', age_at_report=22, sex='Male'),
        SymptomReport(patient_id=patient.id, symptoms='Strong family history of breast and ovarian cancer, maternal aunt and grandmother affected, BRCA1 positive on testing',
                      severity=9, duration='Ongoing surveillance', suspected_condition='Hereditary Breast Cancer (BRCA1)',
                      share_anonymously=True, state='Delhi', age_at_report=35, sex='Female'),
        SymptomReport(patient_id=patient.id, symptoms='Neonatal seizures, metabolic acidosis, lethargy, feeding difficulty, developmental delay',
                      severity=10, duration='From birth', suspected_condition='Organic Acidaemia',
                      share_anonymously=False, state='Tamil Nadu', age_at_report=0, sex='Male'),
    ]
    db.session.add_all(reports)
    db.session.flush()

    projects = [
        Research(researcher_id=researcher.id,
                 title='Genomic Survey of G6PD Variants in South Indian Populations',
                 description='A comprehensive study mapping G6PD deficiency variants across Tamil Nadu, Kerala, and Andhra Pradesh to identify population-specific enzyme activity patterns and develop targeted point-of-care screening protocols for primary health centres.',
                 funding_goal=2500000, funding_raised=1875000, patient_slots=500, patient_enrolled=347, status='active'),
        Research(researcher_id=researcher.id,
                 title='Thalassaemia Carrier Screening in Urban Gujarat',
                 description='Population-level carrier screening program for beta-thalassaemia in Ahmedabad and Surat, integrated with genetic counselling and marriage-advisory services. Aims to reduce disease incidence by 60% in one generation through pre-marital screening.',
                 funding_goal=5000000, funding_raised=2100000, patient_slots=10000, patient_enrolled=4230, status='active'),
        Research(researcher_id=researcher.id,
                 title='Sickle Cell Disease Registry — Tribal Belts of Central India',
                 description='Establishing the first longitudinal registry for sickle cell disease across tribal communities in Odisha, Chhattisgarh, and Maharashtra, including treatment outcomes, hydroxyurea response data, and quality-of-life measures.',
                 funding_goal=3500000, funding_raised=980000, patient_slots=2000, patient_enrolled=612, status='active'),
    ]
    db.session.add_all(projects)
    db.session.flush()

    fundings = [
        Funding(ngo_id=ngo_user.id, research_id=projects[0].id, amount=750000,
                message='Committed to advancing genetic health equity in South India. Proud to support this foundational work.'),
        Funding(ngo_id=ngo_user.id, research_id=projects[1].id, amount=500000,
                message='Reducing the burden of thalassaemia on families is our mission. This carrier screening model is exactly right.'),
        Funding(ngo_id=ngo_user.id, research_id=projects[2].id, amount=250000,
                message='Tribal health equity in genetic diseases is critically underfunded. Happy to contribute to this registry.'),
    ]
    db.session.add_all(fundings)

    posts = [
        CommunityPost(patient_id=patient.id, title='Living with G6PD — what I wish I knew earlier',
                      content='I was diagnosed with G6PD deficiency at 25 after a haemolytic crisis following an infection treated with antimalarials. The doctor never warned me about drug interactions. Has anyone else had this experience? I now carry a card listing safe and unsafe medications. Happy to share the list if helpful.',
                      anonymous=False, replies=12),
        CommunityPost(patient_id=patient.id, title='Thalassaemia transfusion centres in Chennai?',
                      content='My son (6 years) needs monthly transfusions. We just moved from Coimbatore to Chennai. Looking for reliable transfusion centres that have a good blood bank and paediatric haematology team. Any recommendations from the community?',
                      anonymous=False, replies=7),
        CommunityPost(patient_id=patient.id, title='Pre-marital genetic testing — our experience',
                      content='My fiancé and I both got tested before our wedding. We discovered we are both beta-thalassaemia carriers. Sharing our journey of exploring options including PGT-M IVF at a centre in Hyderabad. Ask me anything — we want other couples to not face this unprepared.',
                      anonymous=True, replies=23),
        CommunityPost(patient_id=patient.id, title='PMJAY coverage for whole-exome sequencing?',
                      content='Has anyone successfully claimed Ayushman Bharat coverage for whole-exome sequencing? Our son has an undiagnosed rare condition and the test costs Rs 45,000. The hospital says it is not covered under PMJAY. Is there an appeal process? Any alternative funding schemes?',
                      anonymous=False, replies=5),
        CommunityPost(patient_id=patient.id, title='Sickle cell newborn screening — Odisha positive experience',
                      content='Our district hospital just started newborn screening for sickle cell disease as part of the national Sickle Cell Mission. Our daughter was detected positive at birth. We were immediately referred to the district haematologist. Early detection has made a real difference. Sharing this positive story to spread awareness.',
                      anonymous=False, replies=18),
    ]
    db.session.add_all(posts)

    flagged = [
        FlaggedCase(doctor_id=doctor.id, age_range='25-35', sex='Male',
                    symptoms='Recurrent haemolysis post-infection and after certain medications, jaundice, dark urine, pallor, no prior formal diagnosis',
                    suspected_condition='G6PD Deficiency',
                    investigations='G6PD enzyme assay (request when patient is NOT in acute crisis), CBC, reticulocyte count, LFT, Coombs test (direct/indirect)',
                    referral_needed=False,
                    notes='Patient from fishing community, Kerala coast. G6PD Mediterranean variant is highly prevalent in this demographic. Educate patient on safe/unsafe drugs and foods.',
                    state='Kerala'),
        FlaggedCase(doctor_id=doctor.id, age_range='5-10', sex='Male',
                    symptoms='Progressive proximal muscle weakness, difficulty climbing stairs, rising from floor using Gower manoeuvre, calf pseudohypertrophy, no sensory deficit',
                    suspected_condition='Duchenne Muscular Dystrophy',
                    investigations='Serum CK (typically >10,000 IU/L in DMD), EMG, muscle biopsy (if genetic panel inconclusive), DMD gene deletion/duplication panel (MLPA), full DMD sequencing',
                    referral_needed=True,
                    notes='Maternal uncle reportedly had similar presentation and died in his 20s — X-linked inheritance pattern consistent. Urgent referral to neuromuscular clinic. Mother needs carrier testing. Family genetic counselling essential.',
                    state='Kerala'),
        FlaggedCase(doctor_id=doctor.id, age_range='0-2', sex='Female',
                    symptoms='Neonatal hyperbilirubinaemia requiring phototherapy, subsequent progressive anaemia, failure to thrive, hepatosplenomegaly at 6 months, pallor',
                    suspected_condition='Beta-Thalassaemia Major',
                    investigations='HPLC (diagnostic), CBC with red cell indices (microcytic hypochromic anaemia), peripheral smear (target cells, nucleated RBCs), serum ferritin, LFT, bone age X-ray',
                    referral_needed=True,
                    notes='Both parents from Sindhi community — high carrier frequency. Parents need urgent HPLC carrier testing. Child will likely require lifelong transfusion programme. Refer to haematologist immediately for transfusion threshold assessment.',
                    state='Kerala'),
    ]
    db.session.add_all(flagged)

    policy = Policy(
        gov_id=gov_user.id,
        title='National Genetic Testing Accessibility Policy 2024',
        content='This policy mandates that all government hospitals with more than 200 beds provide basic genetic counselling services by March 2025. Thalassaemia and sickle cell carrier screening shall be offered free of charge at all PHCs in high-prevalence districts. The Ayushman Bharat scheme is extended to cover genetic testing for confirmed rare diseases up to Rs 50,000 per patient per year. All states are directed to establish at least one Regional Genetics Centre by December 2025.',
        status='active'
    )
    db.session.add(policy)
    db.session.commit()
    print('GeneConnect India: database seeded with demo data.')


# ─────────────────────── INIT ───────────────────────

with app.app_context():
    db.create_all()
    seed_database()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
