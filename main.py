import logging
import multiprocessing
import os
import re
import traceback
import uuid
from logging.handlers import RotatingFileHandler
from typing import Literal

import google.generativeai as genai
import requests
from flask import Flask, request, jsonify, url_for, send_from_directory, render_template, \
    Response, redirect
from google.cloud import speech
from google.cloud import texttospeech
from groq import Groq
from openai import OpenAI
from pydub import AudioSegment


app = Flask(__name__)
# Folder where files will be saved
UPLOAD_FOLDER = 'uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ERROR_LOG_FILE = 'error.log'
DEBUG_LOG_FILE = 'debug.log'


# Ensure the upload folder exists
os.makedirs(UPLOAD_FOLDER, exist_ok=True)




# Error logger with log rotation
error_handler = RotatingFileHandler(ERROR_LOG_FILE, encoding='utf-8', maxBytes=5 * 1024 * 1024, backupCount=3)
error_handler.setLevel(logging.ERROR)
error_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
app.logger.addHandler(error_handler)

# Debugging logger with log rotation
debug_logger = logging.getLogger('debug_logger')
debug_logger.setLevel(logging.DEBUG)
debug_handler = RotatingFileHandler(DEBUG_LOG_FILE, encoding='utf-8', maxBytes=20 * 1024 * 1024, backupCount=3)
debug_handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
debug_logger.addHandler(debug_handler)


@app.errorhandler(Exception)
def handle_exception(e):
    # Write the entire stack trace to the log
    stack_trace = traceback.format_exc()
    app.logger.error(f"Error: {e}\nStack Trace:\n{stack_trace}")
    return jsonify(error=str(e)), 500


@app.route('/')
def home_page():
    return render_template('home.html')


@app.route('/upload_file', methods=['GET', 'POST'])
def upload_and_show_page():
    if request.method == 'POST':
        if 'file' not in request.files:
            return jsonify({"error": "No file part"}), 400
        file = request.files['file']
        if file.filename == '':
            return jsonify({"error": "No selected file"}), 400

        # Generate a unique identifier for the file
        file_ext = os.path.splitext(file.filename)[1]  # Get the file extension
        unique_filename = f"{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        file.save(file_path)

        # Generate the download link using the same UUID used for saving the file
        download_url = url_for('download_page', file_uuid=unique_filename.split('.')[0], _external=True)

        # Log the upload action
        debug_logger.debug(f"File uploaded: {file.filename}, saved as: {unique_filename}")

        return jsonify({"download_url": download_url}), 201

    # If GET request, render the upload page
    return render_template('upload_file.html')


@app.route('/download/<file_uuid>', methods=['GET'])
def download_page(file_uuid):
    # Find the file based on the UUID
    for file_name in os.listdir(app.config['UPLOAD_FOLDER']):
        if file_name.startswith(file_uuid):
            # Log the download action
            debug_logger.debug(f"File download page accessed for file: {file_name}")

            return render_template('download_file.html', file_uuid=file_uuid, file_name=file_name)
    return "File not found", 404


@app.route('/file/<file_uuid>', methods=['GET'])
def serve_file(file_uuid):
    # Find the file based on the UUID
    for filename in os.listdir(app.config['UPLOAD_FOLDER']):
        if filename.startswith(file_uuid):
            # Log the file serving action
            debug_logger.debug(f"Serving file: {filename}")

            return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    return "File not found", 404


@app.route('/list_file', methods=['GET', 'POST'])
def list_files():
    if request.method == 'POST':
        # Handle file deletion
        file_uuid = request.form.get('file_uuid')
        for filename in os.listdir(app.config['UPLOAD_FOLDER']):
            if filename.startswith(file_uuid):
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                os.remove(file_path)

                # Log the deletion action
                debug_logger.debug(f"File deleted: {filename}")

                break
        return redirect(url_for('list_files'))

    files = os.listdir(app.config['UPLOAD_FOLDER'])
    file_info = []
    for filename in files:
        file_uuid = filename.split('.')[0]
        download_url = url_for('serve_file', file_uuid=file_uuid, _external=True)
        download_page_url = url_for('download_page', file_uuid=file_uuid, _external=True)
        file_info.append(
            {'name': filename, 'uuid': file_uuid, 'download_url': download_url, 'download_page_url': download_page_url})

    return render_template('list_files.html', files=file_info)



@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'),
                               'favicon.png', mimetype='image/png')


@app.errorhandler(404)
def page_not_found():
    # כאן תוכל להחזיר HTML מותאם אישית
    return render_template('404.html'), 404