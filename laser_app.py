#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Laser Spectrum Visualization Application
Desktop application for viewing and analyzing laser spectra using PyQt5 and pyqtgraph.
"""

import sys
import os
import math
import re
import numpy as np
from pathlib import Path
from typing import Dict, List, Tuple, Optional
from scipy.ndimage import median_filter

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QDockWidget, QListWidget, QListWidgetItem, QPushButton, QFileDialog,
    QInputDialog, QMessageBox, QLabel, QLineEdit, QGroupBox, QGridLayout,
    QSpinBox, QDoubleSpinBox, QMenu, QAction, QComboBox, QTableWidget,
    QTableWidgetItem, QHeaderView, QSplitter
)
from PyQt5.QtCore import Qt, QSize, pyqtSignal, QObject
from PyQt5.QtGui import QColor, QIcon, QFont, QPixmap

import pyqtgraph as pg
from pyqtgraph import PlotWidget, ViewBox, InfiniteLine


SAMPLING_FREQ_KHZ = 250.0
SAMPLING_FREQ_HZ = 250000.0  # Частота дискретизации в Гц
C_LIGHT = 299792458.0  # Скорость света в вакууме, м/с


class LaserData:
    """Class to store laser spectrum data."""
    
    def __init__(self, name: str, time_ns: float, amplitudes: np.ndarray):
        self.name = name
        self.time_ns = time_ns  # T из названия файла в нс (наносекунды)
        # L = T * c * 10^-9, где T в нс, c - скорость света [м/с]
        # Формула: L = T * c * 10^-9 [м], где T в нс
        self.optical_length = time_ns * C_LIGHT * 1e-9  # L = T * c * 10^-9 [м]
        self.amplitudes = amplitudes.copy()
        self.normalized = True  # Включаем нормировку по умолчанию
        self.smoothing_enabled = False
        self.smoothing_window = 5
        self.file_path = ""
        
    def get_frequencies_khz(self) -> np.ndarray:
        """Calculate frequency values for the spectrum in kHz."""
        n = len(self.amplitudes)
        return np.arange(n) * (SAMPLING_FREQ_KHZ / n)
    
    def get_display_amplitudes(self) -> np.ndarray:
        """Get amplitudes with normalization and smoothing applied if enabled."""
        amps = self.amplitudes.copy()
        if self.normalized:
            amps = amps / self.optical_length
        if self.smoothing_enabled and len(amps) > self.smoothing_window:
            amps = median_filter(amps, size=self.smoothing_window)
        return amps

    def compute_psd(self, bandwidth_khz: float) -> Tuple[np.ndarray, np.ndarray]:
        """Compute spectral power density (SPD) from spectrum data.
        
        Поскольку входные данные - это уже готовый спектр (не временной сигнал),
        используем адаптированную формулу на основе алгоритма spd_calc1 из script_las.m:
        
        В Matlab для временного сигнала: SPD = sqrt(2 * mean_spectrum) / L
        где mean_spectrum = |FFT/fd|^2 усреднённый по фрагментам.
        
        Для готового спектра амплитуд A(f) в радианах:
        SPD(f) = sqrt(2) * A(f) / L [rad/sqrt(Hz)]
        
        Returns (frequencies_khz, spd_values in rad/sqrt(Hz)).
        """
        freqs_khz = self.get_frequencies_khz()
        amps = self.amplitudes.copy()  # Амплитуды спектра в радианах
        
        # Filter out 0-2 Hz (0-0.002 кГц)
        mask = freqs_khz > 0.002
        freqs_khz = freqs_khz[mask]
        amps = amps[mask]
        
        if bandwidth_khz <= 0 or len(freqs_khz) == 0:
            return np.array([]), np.array([])
        
        # Вычисляем SPD для каждой частоты: SPD = sqrt(2) * A / L
        spd_vals = np.sqrt(2.0) * amps / self.optical_length
        
        # Теперь группируем по полосам bandwidth для таблицы
        freq_min = freqs_khz.min()
        freq_max = freqs_khz.max()
        
        centers = []
        spd_grouped = []
        
        center = freq_min + bandwidth_khz / 2.0
        while center <= freq_max - bandwidth_khz / 2.0:
            low = center - bandwidth_khz / 2.0
            high = center + bandwidth_khz / 2.0
            band_mask = (freqs_khz >= low) & (freqs_khz < high)
            band_spd = spd_vals[band_mask]
            
            if len(band_spd) > 0:
                # Усредняем SPD в полосе
                spd_avg = np.mean(band_spd)
                centers.append(center)
                spd_grouped.append(spd_avg)
            
            center += bandwidth_khz
        
        return np.array(centers), np.array(spd_grouped)
    
    def _compute_psd_simple(self, bandwidth_khz: float) -> Tuple[np.ndarray, np.ndarray]:
        """Упрощенный расчет SPD для случаев когда данных меньше 1 секунды.
        
        Для готового спектра: SPD = sqrt(2) * A / L [rad/sqrt(Hz)]
        """
        freqs = self.get_frequencies_khz()
        amps = self.amplitudes.copy()
        
        # Filter out 0-2 Hz (0-0.002 кГц)
        mask = freqs > 0.002
        freqs = freqs[mask]
        amps = amps[mask]
        
        if bandwidth_khz <= 0 or len(freqs) == 0:
            return np.array([]), np.array([])
        
        # Вычисляем SPD для каждой частоты: SPD = sqrt(2) * A / L
        spd_vals = np.sqrt(2.0) * amps / self.optical_length
        
        freq_min = freqs.min()
        freq_max = freqs.max()
        
        centers = []
        spd_grouped = []
        
        center = freq_min + bandwidth_khz / 2.0
        while center <= freq_max - bandwidth_khz / 2.0:
            low = center - bandwidth_khz / 2.0
            high = center + bandwidth_khz / 2.0
            band_mask = (freqs >= low) & (freqs < high)
            band_spd = spd_vals[band_mask]
            
            if len(band_spd) > 0:
                spd_avg = np.mean(band_spd)
                centers.append(center)
                spd_grouped.append(spd_avg)
            
            center += bandwidth_khz
        
        return np.array(centers), np.array(spd_grouped)

    def compute_psd_at_frequency(self, center_khz: float, bandwidth_khz: float) -> float:
        """Compute SPD at a specific center frequency in rad/sqrt(Hz).
        
        Для готового спектра: SPD = sqrt(2) * A / L [rad/sqrt(Hz)]
        """
        freqs = self.get_frequencies_khz()
        amps = self.amplitudes.copy()
        
        mask = freqs > 0.002
        freqs = freqs[mask]
        amps = amps[mask]
        
        if bandwidth_khz <= 0 or len(freqs) == 0:
            return 0.0
        
        low = center_khz - bandwidth_khz / 2.0
        high = center_khz + bandwidth_khz / 2.0
        band_mask = (freqs >= low) & (freqs < high)
        band_amps = amps[band_mask]
        
        if len(band_amps) == 0:
            return 0.0
        
        # Для готового спектра: SPD = sqrt(2) * mean(A) / L
        mean_amp = np.mean(band_amps)
        return np.sqrt(2.0) * mean_amp / self.optical_length


class NoSIPrefixAxisItem(pg.AxisItem):
    """Custom axis item that displays values without SI prefix multipliers."""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.enableAutoSIPrefix(False)
    
    def tickStrings(self, values, scale, spacing):
        """Format tick labels without SI prefixes."""
        if self.logMode:
            strings = []
            for v in values:
                actual = 10 ** v
                if actual == 0:
                    strings.append('0')
                elif abs(actual) >= 1:
                    strings.append(f'{actual:.4g}')
                elif abs(actual) >= 0.001:
                    strings.append(f'{actual:.6f}'.rstrip('0').rstrip('.'))
                else:
                    strings.append(f'{actual:.2e}')
            return strings
        else:
            strings = []
            for v in values:
                if v == 0:
                    strings.append('0')
                elif abs(v) >= 1:
                    strings.append(f'{v:.4g}')
                elif abs(v) >= 0.001:
                    strings.append(f'{v:.6f}'.rstrip('0').rstrip('.'))
                else:
                    strings.append(f'{v:.2e}')
            return strings


class InteractivePlotWidget(PlotWidget):
    """Custom plot widget with enhanced interactivity."""
    
    def __init__(self, parent=None):
        x_axis = NoSIPrefixAxisItem(orientation='bottom')
        y_axis = NoSIPrefixAxisItem(orientation='left')
        
        super().__init__(parent=parent, axisItems={'bottom': x_axis, 'left': y_axis})
        
        self.setLabel('bottom', 'Frequency, kHz')
        self.setLabel('left', 'Amplitude, rad')
        self.setTitle('Laser Source Spectrum')
        self.setLogMode(y=True)
        self.setXRange(0, 250, padding=0)
        
        self.plot_items: Dict[str, pg.PlotDataItem] = {}
        self.colors = [
            (255, 0, 0), (0, 0, 255), (0, 128, 0), (255, 165, 0),
            (128, 0, 128), (0, 128, 128), (255, 192, 203), (165, 42, 42),
        ]
        self.color_index = 0
        
        self.setMouseEnabled(x=True, y=True)
        
        self.legend = self.addLegend(offset=(50, 50))
        try:
            self.legend.setMovable(True)
        except AttributeError:
            try:
                self.legend.setFlag(self.legend.GraphicsItemFlag.ItemIsMovable, True)
            except Exception:
                pass
        
        # Для отображения координат точки при клике
        self.current_spd_unit = "urad"  # "urad" или "dB"
        self.spd_data_cache: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        self.current_plot_mode = None  # Будет установлен извне
        
        # Добавляем обработку кликов для отображения координат
        self.scene().sigMouseClicked.connect(self.on_scene_clicked)
    
    def on_scene_clicked(self, event):
        """Обработка клика по графику для отображения координат точки."""
        if event.button() != Qt.LeftButton:
            return
        
        pos = event.scenePos()
        view_pos = self.mapFromScene(pos)
        plot_pos = self.mapToView(view_pos)
        x_val = plot_pos.x()
        y_val = plot_pos.y()
        
        if self.current_plot_mode != LaserSpectrumApp.PLOT_PSD:
            return
        
        # Находим ближайшую точку данных
        for laser_name, (freqs, vals) in self.spd_data_cache.items():
            if len(freqs) == 0:
                continue
            # Находим индекс ближайшей частоты
            idx = np.argmin(np.abs(freqs - x_val))
            if idx < len(freqs):
                freq = freqs[idx]
                val = vals[idx]  # val в rad/sqrt(Hz)
                
                # Формируем строку для отображения в зависимости от единиц
                if self.current_spd_unit == "dB":
                    # dB относительно 1 rad/sqrt(Hz): 20*log10(val)
                    val_db = 20 * np.log10(max(val, 1e-30))
                    msg = f"{laser_name}\nf = {freq:.3f} кГц\nSPD = {val_db:.2f} дБ отн. рад/Гц^(1/2)"
                else:
                    # мкрад/sqrt(Hz)
                    val_urad = val * 1e6  # переводим из rad в мкрад
                    msg = f"{laser_name}\nf = {freq:.3f} кГц\nSPD = {val_urad:.4f} мкрад/Гц^(1/2)"
                
                QMessageBox.information(self, "Значение СПШ", msg)
                return
        
    def get_next_color(self):
        color = self.colors[self.color_index % len(self.colors)]
        self.color_index += 1
        return color

    def add_laser_plot(self, laser_data: LaserData) -> None:
        """Add a laser spectrum to the plot."""
        frequencies = laser_data.get_frequencies_khz()
        amplitudes = laser_data.get_display_amplitudes()
        
        mask = frequencies > 0.002
        frequencies = frequencies[mask]
        amplitudes = amplitudes[mask]
        amplitudes = np.maximum(amplitudes, 1e-10)
        
        color = self.get_next_color()
        
        plot_item = self.plot(
            frequencies, amplitudes,
            name=laser_data.name,
            pen=pg.mkPen(color=color, width=2)
        )
        
        self.plot_items[laser_data.name] = plot_item
        
    def remove_laser_plot(self, laser_name: str) -> None:
        """Remove a laser spectrum from the plot."""
        if laser_name in self.plot_items:
            self.removeItem(self.plot_items[laser_name])
            del self.plot_items[laser_name]
            self.color_index = max(0, self.color_index - 1)
    
    def update_laser_plot(self, laser_data: LaserData) -> None:
        """Update an existing laser plot."""
        if laser_data.name in self.plot_items:
            frequencies = laser_data.get_frequencies_khz()
            amplitudes = laser_data.get_display_amplitudes()
            
            mask = frequencies > 0.002
            frequencies = frequencies[mask]
            amplitudes = amplitudes[mask]
            amplitudes = np.maximum(amplitudes, 1e-10)
            
            self.plot_items[laser_data.name].setData(frequencies, amplitudes)
    
    def clear_all_plots(self) -> None:
        """Remove all plot items."""
        for name in list(self.plot_items.keys()):
            self.removeItem(self.plot_items[name])
        self.plot_items.clear()
        self.spd_data_cache.clear()
        self.color_index = 0

    def add_psd_plot(self, laser_data: LaserData, bandwidth_khz: float) -> None:
        """Add a SPD plot for a laser in rad/sqrt(Hz).
        
        Отображение в мкрад/Гц^(1/2) или дБ отн. рад/Гц^(1/2) в зависимости от current_spd_unit.
        Данные в кэше сохраняются в rad/sqrt(Hz) для корректного отображения при клике.
        Оформление графика как в Matlab script_las.m: логарифмическая шкала по X, 
        подписи осей 'Частота, Гц' и 'СПШ, дБ отн. рад/√Гц' (или 'SPD, urad/sqrt(Hz)').
        """
        centers, spd_vals = laser_data.compute_psd(bandwidth_khz)
        if len(centers) == 0:
            return
        
        # Сохраняем данные для отображения по клику (в rad/sqrt(Hz))
        self.spd_data_cache[laser_data.name] = (centers.copy(), spd_vals.copy())
        
        # Преобразуем значения в зависимости от текущей единицы измерения
        display_vals = spd_vals.copy()
        if self.current_spd_unit == "urad":
            # Переводим из rad/sqrt(Hz) в мкрад/sqrt(Hz) (микрорадианы)
            display_vals = spd_vals * 1e6
            y_label = 'SPD, мкрад/Гц^(1/2)'
        else:  # dB
            # Переводим в дБ относительно 1 rad/sqrt(Hz): 20*log10(val)
            # В Matlab: 20*log10(SS/L), где SS/L - это rad/sqrt(Hz)
            display_vals = 20 * np.log10(np.maximum(spd_vals, 1e-30))
            y_label = 'СПШ, дБ отн. рад/Гц^(1/2)'
        
        display_vals = np.maximum(display_vals, -200)  # Защита от слишком малых значений
        
        color = self.get_next_color()
        
        plot_item = self.plot(
            centers, display_vals,
            name=laser_data.name,
            pen=pg.mkPen(color=color, width=2)
        )
        
        self.plot_items[laser_data.name] = plot_item
        self.setLabel('left', y_label)
        self.setLabel('bottom', 'Частота, Гц')
        
        # Устанавливаем логарифмическую шкалу по X как в Matlab script_las.m
        self.setLogMode(x=True, y=False)
        
        # Включаем сетку как в Matlab
        self.showGrid(x=True, y=True, alpha=0.5)

    def reset_zoom(self) -> None:
        """Reset zoom to default range."""
        self.setXRange(0, 250, padding=0)
        self.autoRange(axis='y')
    
    def set_axis_ranges(self, x_min: float, x_max: float, y_min: float, y_max: float) -> None:
        """Set custom axis ranges."""
        try:
            if x_min < x_max:
                self.setXRange(x_min, x_max, padding=0)
            if y_min > 0 and y_min < y_max:
                self.setYRange(math.log10(y_min), math.log10(y_max), padding=0)
        except Exception as e:
            print(f"Error setting axis ranges: {e}")
    
    def save_plot(self, file_path: str) -> None:
        """Save plot to PNG file using QPixmap grab."""
        try:
            pixmap = self.grab()
            pixmap.save(file_path, 'PNG')
        except Exception as e:
            raise Exception(f"Failed to save plot: {e}")


class LaserSpectrumApp(QMainWindow):
    """Main application window."""
    
    PLOT_SPECTRUM = "Laser Source Spectrum"
    PLOT_PSD = "Spectral Power Density"
    
    def __init__(self):
        super().__init__()
        
        self.setWindowTitle('Laser Spectrum Visualization')
        self.setGeometry(100, 100, 1400, 800)
        
        self.lasers: Dict[str, LaserData] = {}
        self.current_plot_mode = self.PLOT_SPECTRUM
        
        self.create_widgets()
        self.create_menu()
        self.apply_stylesheet()
        
    def create_widgets(self) -> None:
        """Create main UI widgets."""
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QHBoxLayout(central_widget)
        
        # Left: plot + PSD table (vertical splitter)
        left_splitter = QSplitter(Qt.Vertical)
        
        # Plot area with mode selector on top
        plot_container = QWidget()
        plot_vlayout = QVBoxLayout(plot_container)
        plot_vlayout.setContentsMargins(0, 0, 0, 0)
        
        # Plot mode selector (combo box)
        mode_layout = QHBoxLayout()
        mode_layout.addWidget(QLabel("Plot Mode:"))
        self.plot_mode_combo = QComboBox()
        self.plot_mode_combo.addItem(self.PLOT_SPECTRUM)
        self.plot_mode_combo.addItem(self.PLOT_PSD)
        self.plot_mode_combo.currentTextChanged.connect(self.on_plot_mode_changed)
        mode_layout.addWidget(self.plot_mode_combo)
        mode_layout.addStretch()
        plot_vlayout.addLayout(mode_layout)
        
        # Plot widget
        self.plot_widget = InteractivePlotWidget()
        plot_vlayout.addWidget(self.plot_widget)
        
        left_splitter.addWidget(plot_container)
        
        # PSD frequency table (hidden by default)
        self.psd_panel = QWidget()
        psd_layout = QVBoxLayout(self.psd_panel)
        
        psd_header = QHBoxLayout()
        psd_header.addWidget(QLabel("PSD Bandwidth (kHz):"))
        self.bandwidth_input = QDoubleSpinBox()
        self.bandwidth_input.setRange(0.001, 125)
        self.bandwidth_input.setDecimals(3)
        self.bandwidth_input.setValue(1.0)
        self.bandwidth_input.valueChanged.connect(self.on_psd_params_changed)
        psd_header.addWidget(self.bandwidth_input)
        
        # Выбор единиц измерения для SPD графика
        psd_header.addWidget(QLabel("Units:"))
        self.spd_unit_combo = QComboBox()
        self.spd_unit_combo.addItem("мкрад/Гц^(1/2)")
        self.spd_unit_combo.addItem("дБ отн. рад/Гц^(1/2)")
        self.spd_unit_combo.currentTextChanged.connect(self.on_spd_unit_changed)
        psd_header.addWidget(self.spd_unit_combo)
        
        psd_header.addStretch()
        
        recalc_btn = QPushButton("Recalculate")
        recalc_btn.clicked.connect(self.recalculate_psd)
        psd_header.addWidget(recalc_btn)
        
        psd_layout.addLayout(psd_header)
        
        # Center frequencies table
        psd_layout.addWidget(QLabel("Center Frequencies for PSD Calculation (kHz):"))
        
        freq_table_controls = QHBoxLayout()
        add_freq_btn = QPushButton("+ Add Frequency")
        add_freq_btn.clicked.connect(self.add_center_frequency)
        freq_table_controls.addWidget(add_freq_btn)
        
        remove_freq_btn = QPushButton("- Remove Selected")
        remove_freq_btn.clicked.connect(self.remove_center_frequency)
        freq_table_controls.addWidget(remove_freq_btn)
        
        calc_table_btn = QPushButton("Calculate Table")
        calc_table_btn.clicked.connect(self.calculate_psd_table)
        freq_table_controls.addWidget(calc_table_btn)
        
        freq_table_controls.addStretch()
        psd_layout.addLayout(freq_table_controls)
        
        # Frequency input table
        self.freq_table = QTableWidget(0, 1)
        self.freq_table.setHorizontalHeaderLabels(["Center Freq (kHz)"])
        self.freq_table.horizontalHeader().setStretchLastSection(True)
        self.freq_table.setMaximumHeight(150)
        psd_layout.addWidget(self.freq_table)
        
        # Results table
        psd_layout.addWidget(QLabel("PSD Results (rad/sqrt(kHz)):"))
        self.psd_results_table = QTableWidget(0, 1)
        self.psd_results_table.setHorizontalHeaderLabels(["Freq (kHz)"])
        self.psd_results_table.horizontalHeader().setStretchLastSection(False)
        self.psd_results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        psd_layout.addWidget(self.psd_results_table)
        
        self.psd_panel.setVisible(False)
        left_splitter.addWidget(self.psd_panel)
        
        main_layout.addWidget(left_splitter, 1)
        
        # Right panel with controls
        right_panel = QWidget()
        right_panel.setFixedWidth(280)
        right_layout = QVBoxLayout(right_panel)
        
        # Axis range controls
        range_group = QGroupBox("Axis Ranges")
        range_layout = QGridLayout(range_group)
        
        range_layout.addWidget(QLabel("X (kHz):"), 0, 0)
        self.x_min_input = QDoubleSpinBox()
        self.x_min_input.setRange(-1e6, 1e6)
        self.x_min_input.setDecimals(3)
        self.x_min_input.setValue(0)
        range_layout.addWidget(QLabel("Min:"), 0, 1)
        range_layout.addWidget(self.x_min_input, 0, 2)
        
        self.x_max_input = QDoubleSpinBox()
        self.x_max_input.setRange(-1e6, 1e6)
        self.x_max_input.setDecimals(3)
        self.x_max_input.setValue(250)
        range_layout.addWidget(QLabel("Max:"), 0, 3)
        range_layout.addWidget(self.x_max_input, 0, 4)
        
        range_layout.addWidget(QLabel("Y (rad):"), 1, 0)
        self.y_min_input = QDoubleSpinBox()
        self.y_min_input.setRange(0, 1e10)
        self.y_min_input.setValue(1e-6)
        self.y_min_input.setDecimals(10)
        self.y_min_input.setStepType(QDoubleSpinBox.AdaptiveDecimalStepType)
        range_layout.addWidget(QLabel("Min:"), 1, 1)
        range_layout.addWidget(self.y_min_input, 1, 2)
        
        self.y_max_input = QDoubleSpinBox()
        self.y_max_input.setRange(0, 1e10)
        self.y_max_input.setValue(10)
        self.y_max_input.setDecimals(10)
        self.y_max_input.setStepType(QDoubleSpinBox.AdaptiveDecimalStepType)
        range_layout.addWidget(QLabel("Max:"), 1, 3)
        range_layout.addWidget(self.y_max_input, 1, 4)
        
        right_layout.addWidget(range_group)
        
        button_layout = QHBoxLayout()
        apply_btn = QPushButton("Apply")
        apply_btn.clicked.connect(self.apply_axis_ranges)
        button_layout.addWidget(apply_btn)
        
        reset_btn = QPushButton("Reset Scale")
        reset_btn.clicked.connect(self.reset_zoom)
        button_layout.addWidget(reset_btn)
        right_layout.addLayout(button_layout)
        
        autoscale_btn = QPushButton("Auto Scale")
        autoscale_btn.clicked.connect(self.auto_scale)
        right_layout.addWidget(autoscale_btn)
        
        save_btn = QPushButton("Save Plot (PNG)")
        save_btn.clicked.connect(self.save_plot)
        right_layout.addWidget(save_btn)
        
        right_layout.addStretch()
        
        main_layout.addWidget(right_panel, 0)
        
        # Left dock widget with laser list
        self.create_dock_widget()
        
    def create_dock_widget(self) -> None:
        """Create left dock widget with laser list."""
        dock = QDockWidget("Laser Sources", self)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        
        dock_widget = QWidget()
        dock_layout = QVBoxLayout(dock_widget)
        
        self.laser_list = QListWidget()
        self.laser_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.laser_list.customContextMenuRequested.connect(self.show_context_menu)
        self.laser_list.itemSelectionChanged.connect(self.on_laser_selected)
        dock_layout.addWidget(self.laser_list)
        
        add_btn = QPushButton("+ Import Spectrum")
        add_btn.clicked.connect(self.import_laser)
        dock_layout.addWidget(add_btn)
        
        dock.setWidget(dock_widget)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        
    def create_menu(self) -> None:
        """Create menu bar."""
        menubar = self.menuBar()
        
        file_menu = menubar.addMenu("File")
        import_action = QAction("Import Spectrum...", self)
        import_action.triggered.connect(self.import_laser)
        file_menu.addAction(import_action)
        file_menu.addSeparator()
        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        view_menu = menubar.addMenu("View")
        reset_action = QAction("Reset Scale", self)
        reset_action.triggered.connect(self.reset_zoom)
        view_menu.addAction(reset_action)

    # --- Plot mode switching ---
    
    def on_plot_mode_changed(self, mode_text: str) -> None:
        """Handle plot mode change from combo box."""
        self.current_plot_mode = mode_text
        
        # Передаем текущий режим в plot_widget для обработки кликов
        self.plot_widget.current_plot_mode = mode_text
        
        if mode_text == self.PLOT_PSD:
            self.psd_panel.setVisible(True)
            self.plot_widget.setTitle('Spectral Power Density')
            # Метка оси Y устанавливается в add_psd_plot в зависимости от единиц
        else:
            self.psd_panel.setVisible(False)
            self.plot_widget.setTitle('Laser Source Spectrum')
            self.plot_widget.setLabel('left', 'Amplitude, rad')
        
        self.refresh_plot()
    
    def refresh_plot(self) -> None:
        """Redraw all plots based on current mode."""
        self.plot_widget.clear_all_plots()
        
        if self.current_plot_mode == self.PLOT_SPECTRUM:
            for laser in self.lasers.values():
                self.plot_widget.add_laser_plot(laser)
        elif self.current_plot_mode == self.PLOT_PSD:
            bandwidth = self.bandwidth_input.value()
            for laser in self.lasers.values():
                self.plot_widget.add_psd_plot(laser, bandwidth)
    
    def on_psd_params_changed(self) -> None:
        """Handle PSD bandwidth change."""
        if self.current_plot_mode == self.PLOT_PSD:
            self.refresh_plot()
    
    def on_spd_unit_changed(self, unit_text: str) -> None:
        """Handle SPD unit change."""
        # Устанавливаем единицы измерения в plot_widget
        if "мкрад" in unit_text and "дБ" not in unit_text:
            self.plot_widget.current_spd_unit = "urad"
        else:
            self.plot_widget.current_spd_unit = "dB"
        
        if self.current_plot_mode == self.PLOT_PSD:
            self.refresh_plot()

    def recalculate_psd(self) -> None:
        """Recalculate PSD plots and table."""
        self.refresh_plot()
        self.calculate_psd_table()

    # --- Center frequency table ---
    
    def add_center_frequency(self) -> None:
        """Add a row to the center frequency table."""
        row = self.freq_table.rowCount()
        self.freq_table.insertRow(row)
        item = QTableWidgetItem("10.0")
        self.freq_table.setItem(row, 0, item)
    
    def remove_center_frequency(self) -> None:
        """Remove selected row from center frequency table."""
        rows = set()
        for item in self.freq_table.selectedItems():
            rows.add(item.row())
        for row in sorted(rows, reverse=True):
            self.freq_table.removeRow(row)
    
    def get_center_frequencies(self) -> List[float]:
        """Get list of center frequencies from the table."""
        freqs = []
        for row in range(self.freq_table.rowCount()):
            item = self.freq_table.item(row, 0)
            if item:
                try:
                    val = float(item.text().replace(',', '.'))
                    freqs.append(val)
                except ValueError:
                    pass
        return freqs
    
    def calculate_psd_table(self) -> None:
        """Calculate SPD values at specified center frequencies for all active lasers.
        
        В таблице значения всегда отображаются в микрорадианах (urad/sqrt(Hz)).
        """
        center_freqs = self.get_center_frequencies()
        if not center_freqs:
            QMessageBox.information(self, "Info", "Add center frequencies to the table first.")
            return
        
        if not self.lasers:
            QMessageBox.information(self, "Info", "No laser sources loaded.")
            return
        
        bandwidth = self.bandwidth_input.value()
        laser_names = list(self.lasers.keys())
        
        # Setup results table: columns = Freq + one per laser
        n_cols = 1 + len(laser_names)
        self.psd_results_table.setRowCount(len(center_freqs))
        self.psd_results_table.setColumnCount(n_cols)
        
        headers = ["Freq (kHz)"] + laser_names
        self.psd_results_table.setHorizontalHeaderLabels(headers)
        
        for row_idx, freq in enumerate(center_freqs):
            freq_item = QTableWidgetItem(f"{freq:.3f}")
            freq_item.setFlags(freq_item.flags() & ~Qt.ItemIsEditable)
            self.psd_results_table.setItem(row_idx, 0, freq_item)
            
            for col_idx, lname in enumerate(laser_names):
                laser = self.lasers[lname]
                spd_val = laser.compute_psd_at_frequency(freq, bandwidth)
                # В таблице отображаем в urad/sqrt(Hz) (умножаем на 1e6)
                spd_urad = spd_val * 1e6
                val_item = QTableWidgetItem(f"{spd_urad:.6e}")
                val_item.setFlags(val_item.flags() & ~Qt.ItemIsEditable)
                self.psd_results_table.setItem(row_idx, col_idx + 1, val_item)
        
        self.psd_results_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)

    # --- Laser import / management ---
        
    def import_laser(self) -> None:
        """Import laser spectrum from file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Spectrum File", "",
            "Text Files (*.txt);;All Files (*)"
        )
        
        if not file_path:
            return
        
        try:
            filename = Path(file_path).stem
            parts = filename.rsplit('_', 1)
            
            if len(parts) != 2:
                QMessageBox.warning(self, "Error",
                    "Invalid filename format.\nUse: 'Laser Name_T.txt' where T is time in nanoseconds (ns)")
                return
            
            laser_name = parts[0]
            try:
                time_ns = float(parts[1].replace(',', '.'))
            except ValueError:
                QMessageBox.warning(self, "Error",
                    "Could not parse time value from filename.")
                return
            
            # Оптическая длина рассчитывается автоматически: L = T * c * 10^-9, где T в нс
            
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            amplitudes = []
            for line in lines:
                line = line.strip()
                if line:
                    try:
                        amp = float(line.replace(',', '.'))
                        amplitudes.append(amp)
                    except ValueError:
                        continue
            
            if not amplitudes:
                QMessageBox.warning(self, "Error", "File contains no numeric data.")
                return
            
            amplitudes = np.array(amplitudes)
            
            laser_data = LaserData(laser_name, time_ns, amplitudes)
            laser_data.file_path = file_path
            
            self.lasers[laser_name] = laser_data
            self.add_laser_to_list(laser_name)
            
            # Add to current plot
            if self.current_plot_mode == self.PLOT_SPECTRUM:
                self.plot_widget.add_laser_plot(laser_data)
            elif self.current_plot_mode == self.PLOT_PSD:
                bandwidth = self.bandwidth_input.value()
                self.plot_widget.add_psd_plot(laser_data, bandwidth)
            
            optical_length = laser_data.optical_length
            QMessageBox.information(self, "Success",
                f"Spectrum '{laser_name}' loaded.\n"
                f"Points: {len(amplitudes)}, Time: {time_ns} ns, Optical length: {optical_length:.4f} m")
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not load file:\n{str(e)}")
    
    def add_laser_to_list(self, laser_name: str) -> None:
        """Add laser to the list widget."""
        item = QListWidgetItem(laser_name)
        item.setData(Qt.UserRole, laser_name)
        self.laser_list.addItem(item)
    
    def show_context_menu(self, position) -> None:
        """Show context menu for laser list."""
        item = self.laser_list.itemAt(position)
        if not item:
            return
        
        laser_name = item.data(Qt.UserRole)
        menu = QMenu()
        
        props_action = QAction("Properties", self)
        props_action.triggered.connect(lambda: self.show_laser_properties(laser_name))
        menu.addAction(props_action)
        menu.addSeparator()
        
        laser = self.lasers[laser_name]
        norm_text = "Disable Normalization" if laser.normalized else "Enable Normalization"
        norm_action = QAction(norm_text, self)
        norm_action.triggered.connect(lambda: self.toggle_normalization(laser_name))
        menu.addAction(norm_action)
        
        smooth_text = "Disable Smoothing" if laser.smoothing_enabled else "Enable Smoothing (Median)"
        smooth_action = QAction(smooth_text, self)
        smooth_action.triggered.connect(lambda: self.toggle_smoothing(laser_name))
        menu.addAction(smooth_action)
        
        if laser.smoothing_enabled:
            window_action = QAction(f"Smoothing Window: {laser.smoothing_window}...", self)
            window_action.triggered.connect(lambda: self.set_smoothing_window(laser_name))
            menu.addAction(window_action)
        
        menu.addSeparator()
        
        delete_action = QAction("Delete", self)
        delete_action.triggered.connect(lambda: self.delete_laser(laser_name))
        menu.addAction(delete_action)
        
        menu.exec_(self.laser_list.mapToGlobal(position))
    
    def show_laser_properties(self, laser_name: str) -> None:
        """Show laser properties dialog."""
        laser = self.lasers[laser_name]
        smooth_info = f"Enabled (window={laser.smoothing_window})" if laser.smoothing_enabled else "Disabled"
        message = (
            f"Name: {laser.name}\n"
            f"Time T: {laser.time_ns} ns\n"
            f"Optical length L: {laser.optical_length:.4f} m\n"
            f"File: {laser.file_path}\n"
            f"Data points: {len(laser.amplitudes)}\n"
            f"Normalization: {'Enabled' if laser.normalized else 'Disabled'}\n"
            f"Smoothing: {smooth_info}"
        )
        QMessageBox.information(self, "Laser Properties", message)
    
    def toggle_normalization(self, laser_name: str) -> None:
        """Toggle normalization for a laser."""
        laser = self.lasers[laser_name]
        laser.normalized = not laser.normalized
        self.refresh_plot()
    
    def toggle_smoothing(self, laser_name: str) -> None:
        """Toggle median smoothing for a laser."""
        laser = self.lasers[laser_name]
        laser.smoothing_enabled = not laser.smoothing_enabled
        self.refresh_plot()
    
    def set_smoothing_window(self, laser_name: str) -> None:
        """Set smoothing window size."""
        laser = self.lasers[laser_name]
        value, ok = QInputDialog.getInt(
            self, "Smoothing Window",
            "Enter median filter window size (odd number):",
            laser.smoothing_window, 3, 201, 2
        )
        if ok:
            if value % 2 == 0:
                value += 1
            laser.smoothing_window = value
            if laser.smoothing_enabled:
                self.refresh_plot()
    
    def delete_laser(self, laser_name: str) -> None:
        """Delete a laser from the list."""
        reply = QMessageBox.question(self, "Confirm",
            f"Delete laser '{laser_name}'?",
            QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            del self.lasers[laser_name]
            self.plot_widget.remove_laser_plot(laser_name)
            
            for i in range(self.laser_list.count()):
                item = self.laser_list.item(i)
                if item.data(Qt.UserRole) == laser_name:
                    self.laser_list.takeItem(i)
                    break
    
    def on_laser_selected(self) -> None:
        """Handle laser selection in list."""
        pass
    
    # --- Axis controls ---
    
    def apply_axis_ranges(self) -> None:
        """Apply custom axis ranges."""
        x_min = self.x_min_input.value()
        x_max = self.x_max_input.value()
        y_min = self.y_min_input.value()
        y_max = self.y_max_input.value()
        self.plot_widget.set_axis_ranges(x_min, x_max, y_min, y_max)
    
    def reset_zoom(self) -> None:
        """Reset zoom to default range."""
        self.plot_widget.reset_zoom()
    
    def auto_scale(self) -> None:
        """Auto-scale plot to fit all data with small padding."""
        if not self.lasers:
            return
        
        all_x_min = float('inf')
        all_x_max = float('-inf')
        all_y_min = float('inf')
        all_y_max = float('-inf')
        
        for laser in self.lasers.values():
            if self.current_plot_mode == self.PLOT_SPECTRUM:
                freqs = laser.get_frequencies_khz()
                amps = laser.get_display_amplitudes()
                mask = freqs > 0.002
                freqs = freqs[mask]
                amps = amps[mask]
            else:
                bandwidth = self.bandwidth_input.value()
                freqs, amps = laser.compute_psd(bandwidth)
            
            if len(freqs) == 0:
                continue
            
            amps = np.maximum(amps, 1e-10)
            
            all_x_min = min(all_x_min, freqs.min())
            all_x_max = max(all_x_max, freqs.max())
            all_y_min = min(all_y_min, amps.min())
            all_y_max = max(all_y_max, amps.max())
        
        if all_x_min == float('inf'):
            return
        
        x_pad = (all_x_max - all_x_min) * 0.05
        y_pad_factor = 0.1
        
        x_range = (all_x_min - x_pad, all_x_max + x_pad)
        y_range = (all_y_min / (10 ** y_pad_factor), all_y_max * (10 ** y_pad_factor))
        
        self.plot_widget.setXRange(x_range[0], x_range[1], padding=0)
        self.plot_widget.setYRange(
            math.log10(max(y_range[0], 1e-10)),
            math.log10(max(y_range[1], 1e-10)), padding=0)
        
        self.x_min_input.setValue(x_range[0])
        self.x_max_input.setValue(x_range[1])
        self.y_min_input.setValue(y_range[0])
        self.y_max_input.setValue(y_range[1])
    
    def save_plot(self) -> None:
        """Save plot to PNG file."""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Plot", "", "PNG Files (*.png);;All Files (*)")
        
        if file_path:
            try:
                self.plot_widget.save_plot(file_path)
                QMessageBox.information(self, "Success", f"Plot saved to:\n{file_path}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"Could not save plot:\n{str(e)}")
    
    def apply_stylesheet(self) -> None:
        """Apply custom stylesheet."""
        stylesheet = """
            QMainWindow {
                background-color: #f0f0f0;
            }
            QPushButton {
                background-color: #0078d4;
                color: white;
                border: none;
                padding: 6px 12px;
                border-radius: 3px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QGroupBox {
                border: 1px solid #cccccc;
                border-radius: 3px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 3px 0 3px;
            }
            QListWidget {
                border: 1px solid #cccccc;
                border-radius: 3px;
                background-color: white;
            }
            QLineEdit, QSpinBox, QDoubleSpinBox {
                border: 1px solid #cccccc;
                border-radius: 3px;
                padding: 4px;
                background-color: white;
            }
            QComboBox {
                border: 1px solid #cccccc;
                border-radius: 3px;
                padding: 4px;
                background-color: white;
                min-width: 200px;
            }
            QTableWidget {
                border: 1px solid #cccccc;
                border-radius: 3px;
                background-color: white;
            }
        """
        self.setStyleSheet(stylesheet)


def main():
    """Main entry point."""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    
    window = LaserSpectrumApp()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
