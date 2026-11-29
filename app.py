from flask import Flask, render_template, redirect, request, url_for, session, flash
import fdb
import hashlib

app = Flask(__name__)
app.secret_key = 'musik-secret-key-2026'
def hash_password(password):
	return hashlib.sha256(password.encode()).hexdigest()

con = fdb.connect(
	dsn='localhost/3050:/rdb/musik.fdb',
	user='sysdba',
	password='masterkey',
	charset='UTF8',
	fb_library_name='/opt/RedDatabase/lib/libfbclient.so'
)

@app.route('/')
def index():
	return render_template('index.html')

@app.route('/tracks')
def tracks():
	cur = con.cursor()
	cur.execute("SELECT ID, TITLE, DURATION FROM TRACKS ORDER BY ID")
	rows = cur.fetchall()
	cur.close()

	print("DEBUG: rows =", rows)

	tracks_list = []
	for row in rows:
		tracks_list.append({
			'id': row[0],
			'title': row[1],
			'duration': row[2]
		})

	print("DEBUG: tracks_list =", tracks_list)

	return render_template('tracks.html', tracks=tracks_list)

@app.route('/track/<int:track_id>')
def track_page(track_id):
	cur = con.cursor()
	cur.execute(""" SELECT T.ID, T.TITLE, T.DURATION, T.AUDIO_URL, 
	A.NAME AS ARTIST_NAME, AL.TITLE AS ALBUM_TITLE, G.NAME AS GENRE_NAME
	FROM TRACKS T
	JOIN ARTISTS A ON T.ARTIST_ID = A.ID
	JOIN ALBUMS AL ON T.ALBUM_ID = AL.ID
	JOIN GENRES G ON T.GENRE_ID = G.ID
	WHERE T.ID = ?
	""", (track_id,))
	row = cur.fetchone()

	if row is None:
		return "Трек не найден", 404

	track = {
		'id': row[0],
		'title': row[1],
		'duration': row[2],
		'audio_url': row[3],
		'artist': row[4],
		'album': row[5],
		'genre': row[6]
	}

	user_id = session.get('user_id')
	cur.execute("SELECT ID FROM FAVORITES WHERE USER_ID = ? AND TRACK_ID = ?", (user_id, track_id))

	is_liked = (cur.fetchone() is not None)
	cur.close()

	user_playlists = []
	if user_id is not None:
		cur = con.cursor()
		cur.execute("SELECT ID, TITLE FROM PLAYLISTS WHERE USER_ID = ? ORDER BY TITLE", (user_id,))
		pl_rows = cur.fetchall()
		cur.close()
		for pl_row in pl_rows:
			user_playlists.append({
				'id': pl_row[0],
				'title': pl_row[1]
			})
		
	return render_template('track.html', track=track, is_liked=is_liked, user_playlists=user_playlists)

@app.route('/register', methods=['GET', 'POST'])
def register():
	if request.method == 'POST':
		login = request.form['login']
		email = request.form['email']
		password = request.form['password']

		cur = con.cursor()
		cur.execute("SELECT ID FROM USERS WHERE LOGIN = ?", (login,))
		
		if cur.fetchone() is not None:
			cur.close()
			flash('Этот логин уже занят')
			return redirect(url_for('register'))
		
		password_hash = hash_password(password)

		cur.execute("INSERT INTO USERS (LOGIN, PASSWORD_HASH, EMAIL, ROLE) " \
		"VALUES (?, ?, ?, 'user')", (login, password_hash, email))
		con.commit()
		cur.close()

		flash('Регистрация удалась! Теперь - войдите')
		return redirect(url_for('login'))

	return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
	if request.method == 'POST':
		login_value = request.form['login']
		password = request.form['password']

		cur = con.cursor()
		cur.execute("SELECT ID, LOGIN, PASSWORD_HASH, ROLE " \
		"FROM USERS WHERE LOGIN = ?", (login_value,))
		user = cur.fetchone()
		cur.close()

		if user is None:
			flash('Неверный логин или пароль')
			return redirect(url_for('login'))

		user_id, user_login, password_hash, role = user

		if hash_password(password) != password_hash:
			flash('Неверный логин или пароль')
			return redirect(url_for('login'))

		session['user_id'] = user_id
		session['login'] = user_login
		session['role'] = role

		flash(f'Добро пожаловать, {user_login}!')
		return redirect(url_for('index'))

	return render_template('login.html')

@app.route('/logout')
def logout():
	session.clear()
	flash('Вы вышли из системы')
	return redirect(url_for('index'))

@app.route('/like/<int:track_id>')
def like_track(track_id):
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите, чтобы лайкать треки')
		return redirect(url_for('login'))
	
	cur = con.cursor()
	cur.execute("SELECT ID FROM FAVORITES WHERE USER_ID = ? AND TRACK_ID = ?", (user_id, track_id))
	if cur.fetchone() is None:
		cur.execute("INSERT INTO FAVORITES (USER_ID, TRACK_ID) VALUES (?, ?)", (user_id, track_id))
		con.commit()
	cur.close()

	return redirect(url_for('track_page', track_id=track_id))

@app.route('/unlike/<int:track_id>')
def unlike_track(track_id):
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите, чтобы управлять избранным')
		return redirect(url_for('login'))

	cur = con.cursor()
	cur.execute("DELETE FROM FAVORITES WHERE USER_ID = ? AND TRACK_ID = ?", (user_id, track_id))
	con.commit()
	cur.close()

	return redirect(url_for('track_page', track_id=track_id))

@app.route('/playlist/create', methods=['GET', 'POST'])
def playlist_create():
	user_id = session.get('user_id')
	if user_id is None:
			flash('Войдите, чтобы создавать плейлисты')
			return redirect(url_for('login'))
	
	if request.method == 'POST':
		title = request.form['title']
		cur = con.cursor()
		cur.execute("INSERT INTO PLAYLISTS (TITLE, USER_ID) "\
		            "VALUES (?, ?)", (title, user_id))
		con.commit()
		cur.close()
		return redirect(url_for('playlists'))
	return render_template('playlist_create.html')

@app.route('/playlists')
def playlists():
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите, чтобы видеть ваши плейлисты')
		return redirect(url_for('login'))

	cur = con.cursor()
	cur.execute("SELECT ID, TITLE, CREATED_AT FROM PLAYLISTS " \
	"WHERE USER_ID = ? ORDER BY CREATED_AT DESC", (user_id,))
	rows = cur.fetchall()
	cur.close()

	playlists_list = []

	for row in rows:
		playlists_list.append({
			'id': row[0],
			'title': row[1],
			'created_at': row[2]
		})

	return render_template('playlists.html', playlists=playlists_list)

@app.route('/playlist/<int:playlist_id>')
def playlist(playlist_id):
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите, чтобы создавать и редактировать плейлисты')
		return redirect(url_for('login'))
	
	cur = con.cursor()
	cur.execute("SELECT ID, TITLE FROM PLAYLISTS WHERE ID = ? AND USER_ID = ?", (playlist_id, user_id))
	playlist_row = cur.fetchone()
	if playlist_row is None:
		cur.close()
		flash('У вас нет доступа к этому плейлисту, либо такого плейлиста нет')
		return redirect(url_for('playlists'))
	
	cur.execute("SELECT T.ID, T.TITLE, A.NAME, PT.POS " \
	"FROM PLAYLISTS_TRACKS PT " \
	"JOIN TRACKS T ON PT.TRACK_ID = T.ID " \
	"JOIN ARTISTS A ON T.ARTIST_ID = A.ID " \
	"WHERE PT.PLAYLIST_ID = ? " \
	"ORDER BY PT.POS", (playlist_id,))
	rows = cur.fetchall()
	cur.close()

	tracks_list = []
	for row in rows:
		tracks_list.append({
			'id': row[0],
			'title': row[1],
			'artist': row[2],
			'position': row[3]
		})
	
	playlist_data = {
		'id': playlist_row[0],
		'title': playlist_row[1]
	}

	return render_template('playlist.html', playlist=playlist_data, tracks=tracks_list)

@app.route('/playlist/<int:playlist_id>/add/<int:track_id>', methods=['POST'])
def playlist_add_track(playlist_id, track_id):
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите, чтобы добавлять треки в плейлист')
		return redirect(url_for('login'))

	cur = con.cursor()
	cur.execute("SELECT ID FROM PLAYLISTS WHERE ID = ? AND USER_ID = ?", (playlist_id, user_id))
	if cur.fetchone() is None:
		cur.close()
		flash('Плейлиста не существует или у вас нет доступа к нему')
		return redirect(url_for('playlists'))

	cur.execute("SELECT ID FROM PLAYLISTS_TRACKS WHERE PLAYLIST_ID = ? AND TRACK_ID = ?", (playlist_id, track_id))
	if cur.fetchone() is not None:
		cur.close()
		flash('Этот трек уже есть в плейлисте')
		return redirect(url_for('playlist', playlist_id=playlist_id))

	cur.execute("SELECT COALESCE(MAX(POS), 0) " \
	            "FROM PLAYLISTS_TRACKS WHERE PLAYLIST_ID = ?", (playlist_id,))
	max_pos = cur.fetchone()[0]
	cur.execute("INSERT INTO PLAYLISTS_TRACKS (PLAYLIST_ID, TRACK_ID, POS) " \
	"VALUES (?, ?, ?)", (playlist_id, track_id, max_pos + 1))
	con.commit()
	cur.close()

	flash('Трек успешно добавлен в плейлист')
	return redirect(url_for('playlist', playlist_id=playlist_id))


@app.route('/playlist/<int:playlist_id>/remove/<int:track_id>', methods=['POST'])
def playlist_remove_track(playlist_id, track_id):
	user_id = session.get('user_id')
	if user_id is None:
		flash('Войдите чтобы удалять треки из плейлиста')
		return redirect(url_for('login'))

	cur = con.cursor()
	cur.execute("SELECT ID FROM PLAYLISTS WHERE ID = ? AND USER_ID = ?", (playlist_id, user_id))
	if cur.fetchone() is None:
		flash('Плейлист не найден или у вас нет доступа к нему')
		return redirect(url_for('playlists'))

	cur.execute("DELETE FROM PLAYLISTS_TRACKS WHERE PLAYLIST_ID = ? AND TRACK_ID = ?", (playlist_id, track_id))
	con.commit()
	cur.close()

	flash('Трек успешно удален из плейлиста')
	return redirect(url_for('playlist', playlist_id=playlist_id))	

if __name__ == '__main__':
	app.run(debug=True)
