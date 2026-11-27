import cv2
import mediapipe as mp
import numpy as np
import tkinter as tk
from tkinter import filedialog
import time
import os
import fitz  # PyMuPDF
import threading
import webbrowser
import http.server
import socketserver

# --- 1. HELP PAGE SERVER ---
def start_help_server():
    PORT = 8080
    DIRECTORY = "help_page"
    
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=DIRECTORY, **kwargs)
            
    def serve():
        with socketserver.TCPServer(("", PORT), Handler) as httpd:
            print(f"Help server running at http://localhost:{PORT}")
            httpd.serve_forever()

    threading.Thread(target=serve, daemon=True).start()
    time.sleep(0.5)
    webbrowser.open(f'http://localhost:{PORT}/index.html')

# --- 2. FILE BROWSER ---
print("Please select a file...")
root = tk.Tk()
root.withdraw() 
document_path = filedialog.askopenfilename(title="Select Image/PDF", filetypes=[("All files", "*.*")])

base_paper = np.zeros((600, 800, 3), dtype=np.uint8)
base_paper[:] = (255, 255, 255)

is_pdf = False
pdf_document = None
current_page_index = 0
total_pages = 1

def load_page(page_num):
    global base_paper, current_page_index
    try:
        if is_pdf and pdf_document:
            page = pdf_document.load_page(page_num)
            pix = page.get_pixmap(matrix=fitz.Matrix(2, 2)) 
            img_array = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
            loaded_img = cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR) if pix.n == 3 else img_array
            base_paper = cv2.resize(loaded_img, (800, 600))
            current_page_index = page_num
        else:
            img_array = np.fromfile(document_path, np.uint8)
            loaded_img = cv2.imdecode(img_array, cv2.IMREAD_UNCHANGED)
            if loaded_img.shape[2] == 4: 
                white_bg = np.ones((loaded_img.shape[0], loaded_img.shape[1], 3), dtype=np.uint8) * 255
                alpha = loaded_img[:, :, 3] / 255.0
                for c in range(3):
                    white_bg[:, :, c] = (alpha * loaded_img[:, :, c] + (1 - alpha) * white_bg[:, :, c])
                loaded_img = white_bg
            base_paper = cv2.resize(loaded_img, (800, 600))
    except Exception as e:
        print(f"Error: {e}")

if document_path:
    if document_path.lower().endswith('.pdf'):
        is_pdf = True
        pdf_document = fitz.open(document_path)
        total_pages = len(pdf_document)
        load_page(0)
    else:
        load_page(0)

paper = base_paper.copy()
ink_layer = np.zeros((600, 800, 4), dtype=np.uint8)
undo_stack = []
MAX_UNDO = 20

# --- 3. MEDIAPIPE & CAMERA ---
mp_hands = mp.solutions.hands
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7, min_tracking_confidence=0.7)
mp_draw = mp.solutions.drawing_utils

cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640) 
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480) 

BOX_X1, BOX_Y1 = 160, 80
BOX_X2, BOX_Y2 = 480, 400

# --- 4. PALETTE ---
palette_colors = [
    (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255), 
    (0, 0, 0), (255, 255, 255), (0, 165, 255), (0, 255, 255)
]
draw_color = (0, 0, 0) 
is_highlighter = False 
palette_open = False
hover_start_time = 0
btn_x, btn_y, btn_w, btn_h = 20, 20, 60, 60

def do_undo():
    global ink_layer
    if len(undo_stack) > 0:
        ink_layer = undo_stack.pop()

def mouse_click(event, x, y, flags, param):
    global palette_open, draw_color, is_highlighter
    if event == cv2.EVENT_LBUTTONDOWN:
        if btn_x < x < btn_x + btn_w and btn_y < y < btn_y + btn_h:
            palette_open = not palette_open 
        elif 20 < x < 80 and 100 < y < 160:
            print("Opening Help Page...")
            start_help_server()
        elif palette_open:
            for i, color in enumerate(palette_colors):
                col_x = btn_x + btn_w + (i * 50)
                if col_x < x < col_x + 40 and btn_y < y < btn_y + btn_h:
                    if i == 6: do_undo()
                    elif i == 7:
                        is_highlighter = True
                        draw_color = (0, 255, 255)
                    else:
                        draw_color = color 
                        is_highlighter = False
                    palette_open = False 
                    break

prev_x, prev_y = 0, 0
last_known_x, last_known_y = -1, -1
brush_thickness = 5
current_mode = "IDLE"
stroke_active = False 
page_turn_timer = 0

cv2.namedWindow("2. Your Document")
cv2.setMouseCallback("2. Your Document", mouse_click)

while True:
    success, webcam = cap.read()
    if not success: break

    webcam = cv2.flip(webcam, 1)
    h, w, c = webcam.shape
    results = hands.process(cv2.cvtColor(webcam, cv2.COLOR_BGR2RGB))

    current_mode = "IDLE"
    hand_in_page_mode = False 

    if results.multi_hand_landmarks:
        for hand_landmarks in results.multi_hand_landmarks:
            mp_draw.draw_landmarks(webcam, hand_landmarks, mp_hands.HAND_CONNECTIONS)
            
            index_tip = hand_landmarks.landmark[8]
            raw_cx = int(index_tip.x * w)
            raw_cy = int(index_tip.y * h)

            index_up = hand_landmarks.landmark[8].y < hand_landmarks.landmark[5].y
            middle_up = hand_landmarks.landmark[12].y < hand_landmarks.landmark[9].y
            ring_up = hand_landmarks.landmark[16].y < hand_landmarks.landmark[13].y
            pinky_up = hand_landmarks.landmark[20].y < hand_landmarks.landmark[17].y
            
            # 4-Finger Page Turn
            if index_up and middle_up and ring_up and pinky_up:
                hand_in_page_mode = True
                current_mode = "PAGE_TURN"
                cv2.putText(webcam, "PAGE MODE", (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 255), 2)
                
                if raw_cx < w // 2:
                    cv2.putText(webcam, "< PREV", (20, 150), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                    if page_turn_timer == 0: page_turn_timer = time.time()
                    elif time.time() - page_turn_timer > 1.0: 
                        if is_pdf and current_page_index > 0:
                            load_page(current_page_index - 1)
                            ink_layer[:] = 0
                            undo_stack.clear()
                            page_turn_timer = time.time() 
                else:
                    cv2.putText(webcam, "NEXT >", (w - 200, 150), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                    if page_turn_timer == 0: page_turn_timer = time.time()
                    elif time.time() - page_turn_timer > 1.0: 
                        if is_pdf and current_page_index < total_pages - 1:
                            load_page(current_page_index + 1)
                            ink_layer[:] = 0
                            undo_stack.clear()
                            page_turn_timer = time.time() 
                prev_x, prev_y = 0, 0
                stroke_active = False
                continue 

            scaled_x = max(0, min(int(np.interp(raw_cx, [BOX_X1, BOX_X2], [0, 800])), 799))
            scaled_y = max(0, min(int(np.interp(raw_cy, [BOX_Y1, BOX_Y2], [0, 600])), 599))
            last_known_x, last_known_y = scaled_x, scaled_y

            # Palette Hover
            if btn_x < raw_cx < btn_x + btn_w and btn_y < raw_cy < btn_y + btn_h:
                if not palette_open:
                    if hover_start_time == 0: hover_start_time = time.time()
                    elif time.time() - hover_start_time > 0.5: 
                        palette_open = True
                        hover_start_time = 0
            else:
                hover_start_time = 0 

            if palette_open:
                for i, color in enumerate(palette_colors):
                    col_x = btn_x + btn_w + (i * 50)
                    if col_x < raw_cx < col_x + 40 and btn_y < raw_cy < btn_y + btn_h:
                        if hover_start_time == 0: hover_start_time = time.time()
                        elif time.time() - hover_start_time > 0.3:
                            if i == 6: do_undo()
                            elif i == 7:
                                is_highlighter = True
                                draw_color = (0, 255, 255)
                            else:
                                draw_color = color
                                is_highlighter = False
                            palette_open = False 
                            hover_start_time = 0

            # Modes
            if not palette_open and not (btn_x < raw_cx < btn_x + btn_w + len(palette_colors) * 50 and btn_y < raw_cy < btn_y + btn_h):
                if index_up and middle_up and not ring_up:
                    current_mode = "LASER"
                    prev_x, prev_y = 0, 0
                    stroke_active = False
                elif index_up and middle_up and ring_up:
                    current_mode = "ERASER"
                elif index_up and not middle_up and not ring_up:
                    current_mode = "DRAW"
                elif not index_up:
                    current_mode = "PAUSE"
                    prev_x, prev_y = 0, 0
                    stroke_active = False

                if current_mode in ["DRAW", "ERASER"]:
                    if not stroke_active:
                        undo_stack.append(ink_layer.copy())
                        if len(undo_stack) > MAX_UNDO: undo_stack.pop(0)
                        stroke_active = True
                    if prev_x == 0 and prev_y == 0: prev_x, prev_y = scaled_x, scaled_y
                    
                    if current_mode == "DRAW":
                        cv2.line(ink_layer, (prev_x, prev_y), (scaled_x, scaled_y), (0, 255, 255, 100) if is_highlighter else (*draw_color, 255), 30 if is_highlighter else brush_thickness)
                    else:
                        cv2.line(ink_layer, (prev_x, prev_y), (scaled_x, scaled_y), (0, 0, 0, 0), 40)
                    prev_x, prev_y = scaled_x, scaled_y

    if not hand_in_page_mode: page_turn_timer = 0 
    if not results.multi_hand_landmarks:
        prev_x, prev_y = 0, 0
        current_mode = "IDLE"
        stroke_active = False
        page_turn_timer = 0

    # --- RENDER ---
    ink_alpha = ink_layer[:, :, 3] / 255.0
    display_paper = base_paper.copy()
    for c in range(3):
        display_paper[:, :, c] = (ink_alpha * ink_layer[:, :, c] + (1 - ink_alpha) * display_paper[:, :, c])
    
    if current_mode == "LASER" and last_known_x != -1:
        cv2.circle(display_paper, (last_known_x, last_known_y), 8, (0, 0, 255), -1)
        cv2.circle(display_paper, (last_known_x, last_known_y), 15, (0, 0, 150), 3)

    # Draw Help Button
    cv2.rectangle(display_paper, (20, 100), (80, 160), (255, 100, 0), -1) 
    cv2.rectangle(display_paper, (20, 100), (80, 160), (0, 0, 0), 2)
    cv2.putText(display_paper, "?", (40, 145), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3)

    # Draw Palette UI
    cv2.rectangle(display_paper, (btn_x, btn_y), (btn_x + btn_w, btn_y + btn_h), (150, 150, 150), -1) 
    cv2.rectangle(display_paper, (btn_x, btn_y), (btn_x + btn_w, btn_y + btn_h), (0, 0, 0), 2) 
    
    if not palette_open:
        pts = np.array([[btn_x+15, btn_y+20], [btn_x+45, btn_y+20], [btn_x+30, btn_y+45]], np.int32)
        cv2.fillPoly(display_paper, [pts], (0, 0, 0))
    else:
        cv2.line(display_paper, (btn_x+15, btn_y+15), (btn_x+45, btn_y+45), (0, 0, 0), 3)
        cv2.line(display_paper, (btn_x+45, btn_y+15), (btn_x+15, btn_y+45), (0, 0, 0), 3)
        for i, color in enumerate(palette_colors):
            col_x = btn_x + btn_w + (i * 50)
            cv2.rectangle(display_paper, (col_x, btn_y), (col_x + 40, btn_y + btn_h), color, -1)
            cv2.rectangle(display_paper, (col_x, btn_y), (col_x + 40, btn_y + btn_h), (0, 0, 0), 1)
            if i == 6:
                cv2.putText(display_paper, "U", (col_x+12, btn_y+40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
            elif i == 7:
                cv2.putText(display_paper, "H", (col_x+12, btn_y+40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)

    if last_known_x != -1 and current_mode != "LASER":
        if current_mode == "ERASER":
            cv2.circle(display_paper, (last_known_x, last_known_y), 20, (200, 200, 200), -1)
            cv2.circle(display_paper, (last_known_x, last_known_y), 20, (0, 0, 255), 2)
        else:
            cv2.circle(display_paper, (last_known_x, last_known_y), 8, draw_color, -1) 
            cv2.circle(display_paper, (last_known_x, last_known_y), 8, (0, 0, 0), 2)    

    cv2.imshow("1. Webcam", webcam)
    cv2.imshow("2. Your Document", display_paper)

    key = cv2.waitKey(1) & 0xFF
    if key == ord('q'):
        break
    elif key == ord('c'):
        ink_layer[:] = 0
        undo_stack.clear()

if pdf_document: pdf_document.close()
cap.release()
cv2.destroyAllWindows()