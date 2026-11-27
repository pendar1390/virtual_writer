# 🖐️ virtual Writer 

An AI-powered virtual whiteboard that allows you to draw, erase, highlight, and navigate PDF pages using only your hand gestures via a standard webcam.

## ✨ Features
*   **Draw:** Raise 1 finger (Index) to draw.
*   **Laser Pointer:** Raise 2 fingers (Peace sign) to activate a red presentation laser.
*   **Eraser:** Raise 3 fingers to erase your ink without destroying the PDF underneath.
*   **Page Navigation:** Raise 4 fingers and hold your hand left or right to flip PDF pages.
*   **Highlighter:** Semi-transparent yellow ink for highlighting text.
*   **Native PDF Support:** Load actual `.pdf` files directly (rendered via PyMuPDF).

## 🛠️ Tech Stack
*   **Python** (Core logic)
*   **OpenCV** (Image rendering and webcam feed)
*   **MediaPipe** (Hand tracking AI)
*   **PyMuPDF** (PDF rendering)

## 🚧 Challenges Faced & Lessons Learned
Building this wasn't easy. Here are the main problems I had to solve:

1.  **MediaPipe Version Conflicts:** Newer versions of MediaPipe removed the `mp.solutions` API. I had to figure out how to use the new `mp.tasks` API while keeping the code stable.
2.  **Python 3.13 Incompatibility:** The latest MediaPipe didn't have a wheel for Python 3.13. I had to downgrade my entire environment to Python 3.11 to get it to work.
3.  **Network Restrictions:** Living in a region with strict internet restrictions made downloading packages difficult. I had to use mirror servers (like Tsinghua) to install the dependencies.
4.  **File Path Issues (The Persian Folder Bug):** MediaPipe's C++ engine crashed because my Windows username contained Persian characters (`دسکتاپ`). I had to move the entire project to `C:\virtualwriter` to fix it.
5.  **The "Glass Layer" Eraser:** Painting white over a PDF destroys the document. I created a transparent "ink layer" so the eraser just deletes the ink, revealing the PDF underneath.
6.  **Camera Boundaries:** Stretching my arm to the edges of the webcam was exhausting. I created an invisible "Safe Zone" box that maps to the whole screen, so I only have to move my hand in a small area.

## 🚀 How to Run
1. Clone this repository.
2. Install the requirements:
   ```bash
   pip install opencv-python mediapipe==0.10.21 pymupdf
