# Example of a project that builds the tests of fortest with its own rules.
#
# test/fortest_main.f90 is written by "fortest generate test/". Run this command again after
# adding, renaming, or removing a test. "make test" itself does not need Python.

FC = gfortran
FFLAGS = -Wall -std=f2008

# Option for the directory of the module files. It is -module for ifx.
MODULE_FLAG = -J

# Sources of the Fortran library of fortest.
FORTEST_DIR = ../../fortran/src

BUILD_DIR = build
TEST_PROGRAM = $(BUILD_DIR)/fortest_main

# Objects in the order of their dependencies.
FORTEST_OBJECTS = $(patsubst %,$(BUILD_DIR)/module_fortest_%.o, \
	comparison ansi state report array_assertions assertions runner)
OBJECTS = $(BUILD_DIR)/module_sample.o $(FORTEST_OBJECTS) \
	$(BUILD_DIR)/test_module_sample.o $(BUILD_DIR)/fortest_main.o

.PHONY: all test clean

all: $(TEST_PROGRAM)

test: $(TEST_PROGRAM)
	./$(TEST_PROGRAM)

$(TEST_PROGRAM): $(OBJECTS)
	$(FC) $(FFLAGS) -o $@ $(OBJECTS)

# Compile a source from any of the three directories.
vpath %.f90 src test $(FORTEST_DIR)
$(BUILD_DIR)/%.o: %.f90 | $(BUILD_DIR)
	$(FC) $(FFLAGS) $(MODULE_FLAG) $(BUILD_DIR) -c $< -o $@

$(BUILD_DIR):
	mkdir -p $@

# A file is compiled after the modules that it uses.
$(BUILD_DIR)/module_fortest_report.o: $(patsubst %,$(BUILD_DIR)/module_fortest_%.o,comparison ansi state)
$(BUILD_DIR)/module_fortest_array_assertions.o: $(BUILD_DIR)/module_fortest_report.o
$(BUILD_DIR)/module_fortest_assertions.o: $(BUILD_DIR)/module_fortest_array_assertions.o
$(BUILD_DIR)/module_fortest_runner.o: $(patsubst %,$(BUILD_DIR)/module_fortest_%.o,ansi state)
$(BUILD_DIR)/test_module_sample.o: $(BUILD_DIR)/module_sample.o $(BUILD_DIR)/module_fortest_assertions.o
$(BUILD_DIR)/fortest_main.o: $(BUILD_DIR)/test_module_sample.o $(BUILD_DIR)/module_fortest_runner.o

clean:
	rm -rf $(BUILD_DIR)
