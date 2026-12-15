# libraries
from pathlib import Path

from laplace_log import log
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QPushButton,
    QGridLayout, QMessageBox, QSpinBox,
    QLabel, QHBoxLayout
)
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QIcon
import qdarkstyle

# project
from .widgets import PlotWidget
from ..utils.config_helper import (
    get_from_config, set_in_config
)


class PlotWindow(QWidget):
    '''
    A window widget for live visualization of optimization results.

    PlotWindow manages multiple PlotWidget instances in a grid layout,
    allowing the user to monitor the evolution of inputs and objectives
    during an optimization process. 
    
    It supports dynamic addition and removal of plots, 
    automatic updates when new results are received.
    '''
    MAX_ROWS = 3
    MAX_COLS = 4
    model_sample = pyqtSignal(int)

    def __init__(self):
        '''
        Initialize the PlotWindow instance.

        Set up the GUI, including the "+" button for adding new plots
        and the grid layout for displaying PlotWidget instances. Initializes
        internal state for available keys, stored data, and active plots.
        '''
        super().__init__()

        self.available_keys = [""]            # inputs and objectives availables
        self.plots: list[PlotWidget] = []     # list of plot widget displayed

        self.set_up()      # set the layout
        self.actions()     # set the actions


    def set_up(self) -> None:
        '''Configure the window layout and appearance.'''
        p = Path(__file__)

        # window
        self.setWindowTitle("Live Optimization Plot")
        self.setStyleSheet(qdarkstyle.load_stylesheet(qt_api='pyqt6'))
        self.setGeometry(120, 30, 1000, 700)

        # icon
        icon_path = p.parent / 'icons'
        self.setWindowIcon(QIcon(str(icon_path / 'LOA.png')))

        main_layout = QVBoxLayout(self)

        top_layout = QHBoxLayout()

        # "+" button
        self.add_button = QPushButton("+ Add Plot")
        top_layout.addWidget(self.add_button, stretch=3)
        top_layout.addStretch()

        # model sample
        sample_layout = QHBoxLayout()
        sample_layout.setSpacing(2)
        sample = get_from_config(
            module="plot",
            item="model_sample",
            default_value=1000,
            type=int
        )
        sample_label = QLabel("Model samples")
        sample_label.setToolTip("Define the number of sample to plot the model.")
        self.model_sample_spin = QSpinBox()
        self.model_sample_spin.setToolTip("Define the number of sample to plot the model.")
        self.model_sample_spin.setRange(1, 5000)
        self.model_sample_spin.setValue(sample)

        sample_layout.addWidget(sample_label, stretch=1)
        sample_layout.addWidget(self.model_sample_spin, stretch=1)
        top_layout.addLayout(sample_layout)

        main_layout.addLayout(top_layout)

        # Grid for plots
        self.grid = QGridLayout()
        main_layout.addLayout(self.grid)


    def actions(self) -> None:
        '''Connect signals to their corresponding actions.'''
        # when the add button is clicked, use the add_plot method
        self.add_button.clicked.connect(
            self.add_plot
        )

        # when the model sample spin box is changed, save and emit the value
        self.model_sample_spin.valueChanged.connect(
            self.on_model_sample
        )


    def on_model_sample(self) -> None:
        '''Save and emit the current model_sample value.'''
        val = self.model_sample_spin.value()
        set_in_config(
            module="plot",
            item="model_sample",
            val=val,
        )
        log.debug("Model sample changed.")
        self.model_sample.emit(val)


    def add_plot(self) -> None:
        '''
        Add a new PlotWidget to the window.

        Creates a PlotWidget using the currently available keys, 
        connects its deletion signal, appends it to the list of plots, 
        and refreshes the grid layout. 
        
        Does nothing if the maximum number of plots is reached.
        '''
        if len(self.plots) >= self.MAX_ROWS * self.MAX_COLS:  # if there are more plots than expected
            msg = "Maximum number of plots reached."
            log.warning(msg)
            QMessageBox.warning(                              # show a warning box
                self, 
                "Limit reached",
                msg
            )
            return                                            # ignore the action

        plot = PlotWidget(self.available_keys)                # else add a plot widget
        plot.delete_requested.connect(self.remove_plot)       # set the remove option in the PlotWidget
        
        plot.update_plot_dict(self.data)   # set the current data
        self.plots.append(plot)            # add the plot widget in the list
        self._refresh_grid()               # refresh the display
        log.debug("Plot widget added.")
        
        if self.means is not None:
            plot.set_posterior(
                means=self.means,
                stds=self.stds,
                input_list=self.input_list,
                x_grid=self.x_grid,
                bounds=self.bounds
            )


    def remove_plot(self, plot_widget: PlotWidget) -> None:
        '''
        Remove a PlotWidget from the window.

        Arg:
            plot_widget (PlotWidget): 
                The plot widget to be removed. The widget is deleted
                and the grid layout is refreshed.
        '''
        # remove a plot widget
        self.plots.remove(plot_widget)
        plot_widget.setParent(None)
        plot_widget.deleteLater()

        self._refresh_grid()  # refresh the display
        log.debug("Plot widget removed.")


    def _refresh_grid(self) -> None:
        '''
        Reorganize the PlotWidget grid layout.

        Clears the current grid layout and re-adds all 
        PlotWidgets according to their current order.
        '''
        # Clear the grid
        for i in reversed(range(self.grid.count())):
            self.grid.itemAt(i).widget().setParent(None)

        # Re-add properly
        for index, plot in enumerate(self.plots):
            row = index // self.MAX_COLS
            col = index % self.MAX_COLS
            self.grid.addWidget(plot, row, col)
        log.debug("Plot window refreshed.")


    def add_result(self, result_list: list[dict]) -> None:
        '''
        Update internal data with new optimization results.

        Arg:
            result_list (list of dict): 
                List of result dictionaries from the optimizer. 
                Each dictionary must contain 'inputs' and 'outputs' mappings. 
                Data is extracted using input_map and objective_map metadata 
                and appended to the corresponding lists in self.data. 
                Notifies all PlotWidgets to refresh their visualization.
        '''
        for result in result_list:  # for each measure
            
            # Inputs
            inputs = result.get("inputs", {})
            for display_name, meta in self.input_map.items():   # for each input
                
                address = meta["address"]       # get the address
                position = meta["position"]     # get the position index

                if address in inputs:         # if the address is in the inputs
                    values = inputs[address]  # get the values
                    position_key = str(position)

                    if position_key in values:          # add the position index in the corresponding dict
                        value = values[position_key]
                    
                        if value is not None:
                            self.data[display_name].append(float(value))

            # Objectives
            outputs = result.get("outputs", {})
            for display_name, meta in self.objective_map.items():  # for each objective

                address = meta["address"]      # get the address
                key = meta["key"]              # get the objective key

                if address in outputs:          # if the address is in the objectives
                    payload = outputs[address]  # get the values

                    if key in payload:            # if the key is in the values
                        value = payload[key]
                        self.data[display_name].append(value)   # add the value in the corresponding list

        self.data["iteration"] = range(len(self.data[display_name]))    # make an iteration list

        for plot in self.plots:                 # for each plot
            plot.update_plot_dict(self.data)    # update the current data

        
    def configure_from_form(self, form: dict) -> None:
        '''
        Reset the plotting window using a new optimization form.

        Arg:
            form (dict):
                The optimization form dictionary containing inputs and objectives.
                Extracts input and objective variable metadata and initializes
                data containers for plotting. 
                
                Clears any existing plots and updates the available_keys list.
        '''
        # Clear data and plot list
        self.data = {}
        self.means = None
        self.stds = None
        self.input_list = None
        self.plots.clear()

        # Clear the grid
        for i in reversed(range(self.grid.count())):
            self.grid.itemAt(i).widget().setParent(None)

        self.input_map = {}
        self.objective_map = {}

        # Inputs
        inputs_dict = form.get("inputs", {})
        for display_name, input in inputs_dict.items():   # for each input (display name is the name of the class)

            ip_port = input.address             # get the address
            position = input.position_index     # get the position index

            self.input_map[display_name] = {    # make the input mapping
                "address": ip_port,
                "position": position
            }

            self.data[display_name] = []  # set the data list for this input

        # Objectives
        objectives = form.get("obj", {})
        for display_name, obj_obj in objectives.items():  # for each objective

            ip_port = obj_obj.address           # get the address
            output_key = obj_obj.output_key     # get the key

            self.objective_map[display_name] = {    # make the objective mapping
                "address": ip_port,
                "key": output_key
            }

            self.data[display_name] = []    # set the data list of this objective
        
        self.data["iteration"] = []    # set the iteration list
        
        self.available_keys = list(self.data.keys())    # define the available keys for the plot widgets
        log.debug(f"PlotWindow configured with keys: {self.available_keys}")


    def set_posterior(self, posterior: dict) -> None:
        '''Set the posterior elements and send it to PlotWidgets.'''
        self.means = posterior["means"]
        self.stds = posterior["stds"]
        self.input_list = posterior["input_list"]
        self.x_grid = posterior["x_grid"]
        self.bounds = posterior["bounds"]
        for plot in self.plots:
            plot.set_posterior(
                means=self.means, 
                stds=self.stds, 
                input_list=self.input_list, 
                x_grid=self.x_grid,
                bounds=self.bounds
            )
        log.debug(f"Posterior setted in PlotWindow.")