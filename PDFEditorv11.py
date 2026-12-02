import os
import sys
import shutil
import tempfile
from PIL import Image
# Попытка импорта pdf2image для работы с PDF
try:
    from pdf2image import convert_from_path
    PDF2IMAGE_AVAILABLE = True
except ImportError:
    PDF2IMAGE_AVAILABLE = False

# Попытка импорта pytesseract для OCR
try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# Попытка импорта reportlab для создания PDF с текстовым слоем
try:
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.units import inch
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False

# Найдите путь к плагинам PyQt5 (как было ранее)
try:
    import PyQt5
    base_path = os.path.dirname(PyQt5.__file__)
    possible_paths = [
        os.path.join(base_path, 'Qt5', 'plugins'),
        os.path.join(base_path, 'Qt', 'plugins'),
        os.path.join(base_path, 'plugins'),
        os.path.join(os.path.dirname(base_path), 'PyQt5', 'Qt', 'plugins'),
    ]
    for path in possible_paths:
        if os.path.exists(path):
            qt_plugin_path = path
            os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = qt_plugin_path
            print(f"Установлен путь к плагинам: {qt_plugin_path}")
            break
    else:
        print("Путь к плагинам не найден!")
        print("Содержимое директории PyQt5:", os.listdir(base_path))
except ImportError as e:
    print(f"Ошибка импорта PyQt5: {e}")
    os.environ['QT_QPA_PLATFORM'] = 'xcb'

from PyQt5.QtWidgets import *
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QIcon, QPixmap, QImage

class ImageItem:
    def __init__(self, path, thumb_pil, source_type='image', original_image=None, pdf_path=None, page_num=None):
        self.path = path                # путь для обычных изображений
        self.angle = 0                   # угол поворота
        self.thumb_pil = thumb_pil        # миниатюра для отображения
        self.scale = 1.0                  # масштаб отображения (не влияет на сохранение)
        self.source_type = source_type    # 'image' или 'pdf_page'
        self.original_image = original_image  # для страниц PDF храним полное изображение
        self.pdf_path = pdf_path          # для информации (необязательно)
        self.page_num = page_num           # номер страницы в исходном PDF

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Компоновщик изображений в PDF")
        self.setGeometry(100, 100, 1000, 700)
        self.setAcceptDrops(True)
        
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        
        # Список изображений
        self.list_widget = QListWidget()
        self.base_icon_size = QSize(200, 200)
        self.list_widget.setIconSize(self.base_icon_size)
        self.list_widget.setSelectionMode(QListWidget.SingleSelection)
        main_layout.addWidget(self.list_widget, stretch=3)
        
        # Панель управления
        control_layout = QVBoxLayout()
        main_layout.addLayout(control_layout, stretch=1)
        
        # Группа кнопок для порядка
        order_group = QGroupBox("Порядок")
        order_layout = QVBoxLayout()
        self.btn_up = QPushButton("↑ Вверх")
        self.btn_up.clicked.connect(self.move_up)
        order_layout.addWidget(self.btn_up)
        self.btn_down = QPushButton("↓ Вниз")
        self.btn_down.clicked.connect(self.move_down)
        order_layout.addWidget(self.btn_down)
        order_group.setLayout(order_layout)
        control_layout.addWidget(order_group)
        
        # Группа кнопок для поворота
        rotate_group = QGroupBox("Поворот")
        rotate_layout = QVBoxLayout()
        self.btn_rotate_left = QPushButton("↺ Влево (90°)")
        self.btn_rotate_left.clicked.connect(self.rotate_left)
        rotate_layout.addWidget(self.btn_rotate_left)
        self.btn_rotate_right = QPushButton("↻ Вправо (90°)")
        self.btn_rotate_right.clicked.connect(self.rotate_right)
        rotate_layout.addWidget(self.btn_rotate_right)
        rotate_group.setLayout(rotate_layout)
        control_layout.addWidget(rotate_group)
        
        # Группа кнопок для масштаба
        scale_group = QGroupBox("Масштаб отображения")
        scale_layout = QVBoxLayout()
        scale_info_layout = QHBoxLayout()
        self.scale_label = QLabel("x1.0")
        self.scale_label.setAlignment(Qt.AlignCenter)
        scale_info_layout.addWidget(self.scale_label)
        scale_buttons_layout = QHBoxLayout()
        self.btn_scale_down = QPushButton("− Уменьшить")
        self.btn_scale_down.clicked.connect(self.scale_down)
        scale_buttons_layout.addWidget(self.btn_scale_down)
        self.btn_scale_up = QPushButton("+ Увеличить")
        self.btn_scale_up.clicked.connect(self.scale_up)
        scale_buttons_layout.addWidget(self.btn_scale_up)
        self.btn_scale_reset = QPushButton("↺ Сброс")
        self.btn_scale_reset.clicked.connect(self.scale_reset)
        scale_buttons_layout.addWidget(self.btn_scale_reset)
        scale_layout.addLayout(scale_info_layout)
        scale_layout.addLayout(scale_buttons_layout)
        scale_group.setLayout(scale_layout)
        control_layout.addWidget(scale_group)
        
        # Группа кнопок для управления списком
        manage_group = QGroupBox("Управление")
        manage_layout = QVBoxLayout()
        self.btn_add = QPushButton("📁 Добавить файлы")
        self.btn_add.clicked.connect(self.add_files_dialog)
        manage_layout.addWidget(self.btn_add)
        self.btn_delete = QPushButton("✕ Удалить выбранное")
        self.btn_delete.clicked.connect(self.delete_item)
        manage_layout.addWidget(self.btn_delete)
        self.btn_clear_all = QPushButton("🗑 Очистить всё")
        self.btn_clear_all.clicked.connect(self.clear_all)
        manage_layout.addWidget(self.btn_clear_all)
        self.btn_ocr = QPushButton("🔍 Распознать текст")
        self.btn_ocr.clicked.connect(self.ocr_to_pdf)
        manage_layout.addWidget(self.btn_ocr)
        manage_group.setLayout(manage_layout)
        control_layout.addWidget(manage_group)
        
        control_layout.addStretch()
        
        self.btn_save_pdf = QPushButton("💾 Сохранить PDF (цель 3 МБ)")
        self.btn_save_pdf.clicked.connect(self.save_pdf)
        control_layout.addWidget(self.btn_save_pdf)
        
        self.image_items = []
    
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
    
    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls()]
        self.add_images(files)
    
    def add_files_dialog(self):
        """Открыть диалог выбора файлов (изображения и PDF)"""
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "Выберите изображения или PDF-файлы",
            "",
            "Images and PDF (*.jpg *.jpeg *.png *.bmp *.gif *.tif *.tiff *.pdf);;All files (*.*)"
        )
        if file_paths:
            self.add_images(file_paths)
    
    def add_images(self, paths):
        """Добавить файлы (изображения или PDF) в список"""
        for path in paths:
            if not os.path.isfile(path):
                continue
            ext = os.path.splitext(path)[1].lower()
            
            # Обработка PDF
            if ext == '.pdf':
                if not PDF2IMAGE_AVAILABLE:
                    QMessageBox.critical(
                        self, "Ошибка",
                        "Для работы с PDF требуется библиотека pdf2image и утилита poppler.\n"
                        "Установите их командой:\n"
                        "pip install pdf2image\n\n"
                        "Также установите poppler (например, sudo apt install poppler-utils)"
                    )
                    continue
                try:
                    # Извлекаем все страницы с разрешением 200 DPI (хорошее качество)
                    pages = convert_from_path(path, dpi=200)
                    for i, page in enumerate(pages):
                        page_rgb = page.convert('RGB')
                        # Создаём миниатюру для отображения
                        thumb = page_rgb.copy()
                        thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
                        item_data = ImageItem(
                            path=None,
                            thumb_pil=thumb,
                            source_type='pdf_page',
                            original_image=page_rgb,  # сохраняем полное изображение
                            pdf_path=path,
                            page_num=i
                        )
                        self.image_items.append(item_data)
                        list_item = QListWidgetItem(self.list_widget)
                        self.update_item_icon(len(self.image_items)-1, list_item)
                        list_item.setText(f"{os.path.basename(path)} (стр.{i+1})")
                        self.list_widget.addItem(list_item)
                except Exception as e:
                    QMessageBox.warning(self, "Ошибка", f"Не удалось обработать PDF {path}:\n{str(e)}")
                continue
            
            # Обработка обычных изображений
            if ext not in ('.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp', '.gif'):
                continue
            
            try:
                orig = Image.open(path)
                orig = orig.convert('RGB')
                thumb = orig.copy()
                thumb.thumbnail((800, 800), Image.Resampling.LANCZOS)
                item_data = ImageItem(path, thumb, source_type='image')
                self.image_items.append(item_data)
                list_item = QListWidgetItem(self.list_widget)
                self.update_item_icon(len(self.image_items)-1, list_item)
                list_item.setText(os.path.basename(path))
                self.list_widget.addItem(list_item)
            except Exception as e:
                QMessageBox.warning(self, "Ошибка", f"Не удалось загрузить {path}:\n{str(e)}")
    
    def update_item_icon(self, row, list_item=None):
        """Обновить иконку элемента списка по его индексу"""
        if list_item is None:
            list_item = self.list_widget.item(row)
        item_data = self.image_items[row]
        
        # Поворачиваем миниатюру
        rotated = item_data.thumb_pil.rotate(item_data.angle, expand=True)
        
        # Получаем текущий размер иконки
        icon_size = self.list_widget.iconSize()
        target_width = icon_size.width()
        target_height = icon_size.height()
        
        # Масштабируем под размер иконки
        rotated.thumbnail((target_width, target_height), Image.Resampling.LANCZOS)
        
        # Конвертируем в QPixmap
        data = rotated.tobytes('raw', 'RGB')
        qimage = QImage(data, rotated.width, rotated.height, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qimage)
        icon = QIcon(pixmap)
        list_item.setIcon(icon)
        
        if item_data.source_type == 'pdf_page':
            # Для PDF страниц показываем имя файла и номер страницы
            base = os.path.basename(item_data.pdf_path)
            list_item.setText(f"{base} (стр.{item_data.page_num+1})")
        else:
            list_item.setText(os.path.basename(item_data.path))
    
    def update_current_icon(self):
        """Обновить иконку текущего выбранного элемента"""
        current_row = self.list_widget.currentRow()
        if current_row >= 0:
            self.update_item_icon(current_row)
    
    def move_up(self):
        current_row = self.list_widget.currentRow()
        if current_row <= 0:
            return
        self.image_items[current_row], self.image_items[current_row-1] = \
            self.image_items[current_row-1], self.image_items[current_row]
        item = self.list_widget.takeItem(current_row)
        self.list_widget.insertItem(current_row-1, item)
        self.list_widget.setCurrentRow(current_row-1)
    
    def move_down(self):
        current_row = self.list_widget.currentRow()
        if current_row < 0 or current_row >= self.list_widget.count()-1:
            return
        self.image_items[current_row], self.image_items[current_row+1] = \
            self.image_items[current_row+1], self.image_items[current_row]
        item = self.list_widget.takeItem(current_row)
        self.list_widget.insertItem(current_row+1, item)
        self.list_widget.setCurrentRow(current_row+1)
    
    def rotate_left(self):
        current_row = self.list_widget.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите изображение для поворота")
            return
        self.image_items[current_row].angle = (self.image_items[current_row].angle - 90) % 360
        self.update_item_icon(current_row)
    
    def rotate_right(self):
        current_row = self.list_widget.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите изображение для поворота")
            return
        self.image_items[current_row].angle = (self.image_items[current_row].angle + 90) % 360
        self.update_item_icon(current_row)
    
    def scale_up(self):
        """Увеличить масштаб всех изображений в 1.5 раза"""
        if not self.image_items:
            return
        for item in self.image_items:
            item.scale *= 1.5
        current_size = self.list_widget.iconSize()
        new_width = int(current_size.width() * 1.5)
        new_height = int(current_size.height() * 1.5)
        self.list_widget.setIconSize(QSize(new_width, new_height))
        self.update_all_icons()
        self.scale_label.setText(f"x{self.image_items[0].scale:.1f}")
    
    def scale_down(self):
        """Уменьшить масштаб всех изображений в 1.5 раза"""
        if not self.image_items:
            return
        for item in self.image_items:
            item.scale /= 1.5
        current_size = self.list_widget.iconSize()
        new_width = max(20, int(current_size.width() / 1.5))
        new_height = max(20, int(current_size.height() / 1.5))
        self.list_widget.setIconSize(QSize(new_width, new_height))
        self.update_all_icons()
        self.scale_label.setText(f"x{self.image_items[0].scale:.2f}")
    
    def scale_reset(self):
        """Сбросить масштаб всех изображений к 1.0"""
        if not self.image_items:
            return
        for item in self.image_items:
            item.scale = 1.0
        self.list_widget.setIconSize(self.base_icon_size)
        self.update_all_icons()
        self.scale_label.setText("x1.0")
    
    def update_all_icons(self):
        """Обновить иконки для всех изображений"""
        for i in range(len(self.image_items)):
            self.update_item_icon(i)
    
    def delete_item(self):
        current_row = self.list_widget.currentRow()
        if current_row < 0:
            QMessageBox.information(self, "Информация", "Выберите изображение для удаления")
            return
        self.list_widget.takeItem(current_row)
        del self.image_items[current_row]
    
    def clear_all(self):
        """Очистить все изображения"""
        if not self.image_items:
            return
        reply = QMessageBox.question(
            self, "Подтверждение",
            "Удалить все изображения?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            self.list_widget.clear()
            self.image_items.clear()
            self.scale_label.setText("x1.0")
    
    def ocr_to_pdf(self):
        """Распознать текст и создать PDF с текстовым слоем"""
        if not self.image_items:
            QMessageBox.information(self, "Информация", "Нет изображений для обработки.")
            return
        
        if not TESSERACT_AVAILABLE:
            QMessageBox.critical(
                self, "Ошибка",
                "Для распознавания текста требуется библиотека pytesseract.\n"
                "Установите её командой:\n"
                "pip install pytesseract\n\n"
                "Также установите Tesseract OCR (например, sudo apt install tesseract-ocr)"
            )
            return
        
        if not REPORTLAB_AVAILABLE:
            QMessageBox.critical(
                self, "Ошибка",
                "Для создания PDF с текстовым слоем требуется библиотека reportlab.\n"
                "Установите её командой:\n"
                "pip install reportlab"
            )
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить PDF с распознанным текстом", "",
            "PDF files (*.pdf);;All files (*.*)")
        
        if not file_path:
            return
        
        if not file_path.lower().endswith('.pdf'):
            file_path += '.pdf'
        
        try:
            progress = QProgressDialog("Распознавание текста...", "Отмена", 0, len(self.image_items), self)
            progress.setWindowTitle("OCR")
            progress.setWindowModality(Qt.WindowModal)
            progress.show()
            
            # Создаём PDF с текстовым слоем
            c = canvas.Canvas(file_path)
            
            for idx, item_data in enumerate(self.image_items):
                progress.setValue(idx)
                progress.setLabelText(f"Обработка страницы {idx+1} из {len(self.image_items)}...")
                QApplication.processEvents()
                
                if progress.wasCanceled():
                    break
                
                # Получаем изображение
                if item_data.source_type == 'pdf_page':
                    img = item_data.original_image.copy()
                else:
                    img = Image.open(item_data.path).convert('RGB')
                
                # Применяем поворот если есть
                if item_data.angle != 0:
                    img = img.rotate(item_data.angle, expand=True)
                
                # Получаем размеры изображения
                img_width, img_height = img.size
                
                # Устанавливаем размер страницы PDF в пунктах (1 пункт = 1/72 дюйма)
                # Конвертируем пиксели в пункты (предполагаем 72 DPI для PDF)
                page_width = img_width * 72.0 / 200.0  # 200 DPI - стандартное разрешение
                page_height = img_height * 72.0 / 200.0
                c.setPageSize((page_width, page_height))
                
                # Сохраняем изображение во временный файл
                temp_img = tempfile.NamedTemporaryFile(suffix='.jpg', delete=False)
                temp_img_path = temp_img.name
                temp_img.close()
                img.save(temp_img_path, 'JPEG', quality=95)
                
                # Добавляем изображение на страницу PDF
                c.drawImage(temp_img_path, 0, 0, width=page_width, height=page_height)
                
                # Распознаём текст с координатами
                try:
                    # Получаем данные с координатами слов
                    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT, lang='rus+eng')
                    
                    # Добавляем текстовый слой
                    n_boxes = len(data['text'])
                    for i in range(n_boxes):
                        text = data['text'][i].strip()
                        if text:
                            # Координаты из Tesseract (в пикселях)
                            x = data['left'][i]
                            y = data['top'][i]
                            w = data['width'][i]
                            h = data['height'][i]
                            
                            # Конвертируем координаты в пункты PDF
                            # Tesseract использует верхний левый угол, PDF - нижний левый
                            pdf_x = x * 72.0 / 200.0
                            pdf_y = page_height - (y + h) * 72.0 / 200.0
                            pdf_w = w * 72.0 / 200.0
                            pdf_h = h * 72.0 / 200.0
                            
                            # Размер шрифта в пунктах
                            font_size = max(1, pdf_h * 0.8)
                            
                            # Добавляем невидимый текст
                            c.saveState()
                            c.setFillColorRGB(0, 0, 0, 0)  # Прозрачный текст
                            c.setFont("Helvetica", font_size)
                            
                            # Рисуем текст напрямую на canvas
                            c.drawString(pdf_x, pdf_y, text)
                            c.restoreState()
                
                except Exception as e:
                    print(f"Ошибка OCR для страницы {idx+1}: {e}")
                
                # Удаляем временный файл изображения
                if os.path.exists(temp_img_path):
                    os.unlink(temp_img_path)
                
                # Переходим на следующую страницу
                c.showPage()
            
            # Сохраняем PDF
            c.save()
            
            progress.setValue(len(self.image_items))
            
            file_size = os.path.getsize(file_path)
            QMessageBox.information(
                self, "Успех",
                f"PDF с распознанным текстом сохранён:\n{file_path}\n"
                f"Размер: {file_size/(1024*1024):.2f} МБ"
            )
        
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось создать PDF с распознанным текстом:\n{str(e)}")
    
    def save_pdf(self):
        if not self.image_items:
            QMessageBox.information(self, "Информация", "Нет изображений для сохранения.")
            return
        
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить PDF", "",
            "PDF files (*.pdf);;All files (*.*)")
        
        if not file_path:
            return
        
        if not file_path.lower().endswith('.pdf'):
            file_path += '.pdf'
        
        try:
            target_size = 3 * 1024 * 1024  # 3 МБ
            
            # Подготовим оригинальные изображения (с учетом поворота)
            original_images = []
            for item_data in self.image_items:
                if item_data.source_type == 'pdf_page':
                    # Для PDF страниц используем сохранённое изображение
                    img = item_data.original_image.copy()
                else:
                    # Для обычных изображений открываем файл
                    img = Image.open(item_data.path).convert('RGB')
                
                if item_data.angle != 0:
                    img = img.rotate(item_data.angle, expand=True)
                
                original_images.append(img)
            
            # Функция для пробного сохранения
            def try_save(images, quality):
                temp_file = tempfile.NamedTemporaryFile(suffix='.pdf', delete=False)
                temp_path = temp_file.name
                temp_file.close()
                try:
                    images[0].save(
                        temp_path,
                        save_all=True,
                        append_images=images[1:],
                        quality=quality,
                        optimize=True
                    )
                    size = os.path.getsize(temp_path)
                    return size, temp_path
                except Exception as e:
                    if os.path.exists(temp_path):
                        os.unlink(temp_path)
                    raise e
            
            # Далее код подбора качества и масштабирования остаётся без изменений
            print("Пробуем качество 90...")
            size_90, path_90 = try_save(original_images, 90)
            print(f"Размер при quality=90: {size_90/1024:.1f} КБ")
            
            if size_90 <= target_size:
                shutil.copy2(path_90, file_path)
                os.unlink(path_90)
                QMessageBox.information(
                    self, "Успех", 
                    f"PDF сохранён с качеством 90\n"
                    f"Размер: {size_90/(1024*1024):.2f} МБ"
                )
                return
            
            print("Пробуем качество 70...")
            size_70, path_70 = try_save(original_images, 70)
            print(f"Размер при quality=70: {size_70/1024:.1f} КБ")
            
            if size_70 <= target_size:
                shutil.copy2(path_70, file_path)
                os.unlink(path_70)
                QMessageBox.information(
                    self, "Успех", 
                    f"PDF сохранён с качеством 70\n"
                    f"Размер: {size_70/(1024*1024):.2f} МБ"
                )
                return
            
            print("Пробуем качество 50...")
            size_50, path_50 = try_save(original_images, 50)
            print(f"Размер при quality=50: {size_50/1024:.1f} КБ")
            
            if size_50 <= target_size:
                shutil.copy2(path_50, file_path)
                os.unlink(path_50)
                QMessageBox.information(
                    self, "Успех", 
                    f"PDF сохранён с качеством 50\n"
                    f"Размер: {size_50/(1024*1024):.2f} МБ"
                )
                return
            
            # Если всё ещё больше 3 МБ, пробуем уменьшать разрешение
            print("Качество 50 не помогло, пробуем уменьшать разрешение")
            overshoot = size_50 / target_size
            scale_factor = 1.0 / (overshoot * 1.1)
            scale_factor = max(0.3, min(0.9, scale_factor))
            print(f"Коэффициент масштабирования: {scale_factor:.2f}")
            
            scaled_images = []
            for img in original_images:
                new_size = tuple(max(1, int(dim * scale_factor)) for dim in img.size)
                scaled_img = img.resize(new_size, Image.Resampling.LANCZOS)
                scaled_images.append(scaled_img)
            
            size_scaled, path_scaled = try_save(scaled_images, 70)
            print(f"Размер после масштабирования: {size_scaled/1024:.1f} КБ")
            
            if size_scaled <= target_size:
                shutil.copy2(path_scaled, file_path)
                os.unlink(path_scaled)
                QMessageBox.information(
                    self, "Успех", 
                    f"PDF сохранён:\n{file_path}\n"
                    f"Размер: {size_scaled/(1024*1024):.2f} МБ\n"
                    f"Масштаб: {scale_factor*100:.0f}%, качество: 70"
                )
                return
            
            size_scaled_50, path_scaled_50 = try_save(scaled_images, 50)
            print(f"Размер после масштабирования с quality=50: {size_scaled_50/1024:.1f} КБ")
            
            candidates = [
                (size_90, path_90, 90, 1.0),
                (size_70, path_70, 70, 1.0),
                (size_50, path_50, 50, 1.0),
                (size_scaled, path_scaled, 70, scale_factor),
                (size_scaled_50, path_scaled_50, 50, scale_factor)
            ]
            
            candidates.sort(key=lambda x: x[0])
            
            best_path = None
            best_quality = None
            best_scale = None
            best_size = None
            
            for size, path, quality, scale in candidates:
                if size <= target_size:
                    best_path = path
                    best_quality = quality
                    best_scale = scale
                    best_size = size
                    break
            
            if best_path is None:
                size, path, quality, scale = min(candidates, key=lambda x: x[0])
                best_path = path
                best_quality = quality
                best_scale = scale
                best_size = size
            
            shutil.copy2(best_path, file_path)
            
            for _, path, _, _ in candidates:
                if os.path.exists(path) and path != best_path:
                    os.unlink(path)
            
            size_mb = best_size / (1024 * 1024)
            target_mb = target_size / (1024 * 1024)
            
            message = f"PDF сохранён:\n{file_path}\n"
            message += f"Размер: {size_mb:.2f} МБ"
            
            if best_scale < 1.0:
                message += f"\nМасштаб: {best_scale*100:.0f}%"
            
            message += f"\nКачество: {best_quality}"
            
            if best_size > target_size:
                message += f"\n\n❗ Превышение цели на {((best_size/target_size)-1)*100:.1f}%"
            else:
                message += f"\n\n✓ Целевой размер достигнут"
            
            QMessageBox.information(self, "Успех", message)
        
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить PDF:\n{str(e)}")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())