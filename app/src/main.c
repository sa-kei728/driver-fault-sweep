/* Runs one scenario, and writes what happened. docs/interfaces/program.md describes the options and the output. */

#include <stdint.h>
#include <string.h>

#include <zephyr/arch/posix/posix_trace.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "cmdline.h"
#include "i2c_fault.h"
#include "nsi_main.h"
#include "posix_native_task.h"
#include "scenario.h"

#define EXIT_USAGE 2
/* What native_sim stores for a number that was not given. */
#define NOT_GIVEN  INT32_MAX

static char *scenario_name;
static int fail_number;
static bool detached;
static bool list;

static void add_options(void)
{
	static struct args_struct_t options[] = {
		/* native_sim shows this in the help, but does not check it. */
		{.is_mandatory = true,
		 .option = "scenario",
		 .name = "name",
		 .type = 's',
		 .dest = &scenario_name,
		 .descript = "The scenario to run"},
		{.option = "fail",
		 .name = "number",
		 .type = 'i',
		 .dest = &fail_number,
		 .descript = "Fail this transfer of the operation, counted from 1"},
		{.is_switch = true,
		 .option = "detached",
		 .type = 'b',
		 .dest = &detached,
		 .descript = "Neither record nor fail transfers"},
		{.is_switch = true,
		 .option = "list",
		 .type = 'b',
		 .dest = &list,
		 .descript = "List the scenarios, and run none"},
		ARG_TABLE_ENDMARKER,
	};

	native_add_command_line_opts(options);
}

NATIVE_TASK(add_options, PRE_BOOT_1, 1);

static void stop_for_usage(const char *problem)
{
	printk("%s\n", problem);
	nsi_exit(EXIT_USAGE);
}

static void list_scenarios(void)
{
	for (size_t i = 0; i < scenario_count; i++) {
		printk("@ {\"event\":\"scenario\",\"name\":\"%s\",\"expected_micro\":%lld}\n", scenarios[i].name,
		       scenarios[i].expected_micro);
	}
}

static const struct scenario *find_scenario(void)
{
	for (size_t i = 0; i < scenario_count; i++) {
		if (strcmp(scenarios[i].name, scenario_name) == 0) {
			return &scenarios[i];
		}
	}
	return NULL;
}

static int64_t current_value(const struct scenario *scenario)
{
	int64_t micro;
	int result = scenario->value(scenario->emul, &micro);

	if (result != 0) {
		posix_print_error_and_exit("The driver gives no value: %d\n", result);
	}
	return micro;
}

static void report_transfer(const struct i2c_fault_transfer *transfer)
{
	printk("@ {\"event\":\"transfer\",\"number\":%d,\"address\":%d,\"direction\":\"%s\",\"first_byte\":%d,"
	       "\"length\":%u,\"result\":%d}\n",
	       transfer->number, transfer->address, transfer->read ? "read" : "write", transfer->first_byte,
	       transfer->length, transfer->result);
}

int main(void)
{
	const struct scenario *scenario;
	int result;

	if (list) {
		list_scenarios();
		nsi_exit(0);
	}
	if (scenario_name == NULL) {
		stop_for_usage("--scenario is missing");
	}
	scenario = find_scenario();
	if (scenario == NULL) {
		stop_for_usage("There is no such scenario");
	}
	if (fail_number < 1) {
		stop_for_usage("Transfers count from 1");
	}
	if (detached && fail_number != NOT_GIVEN) {
		stop_for_usage("Without recording, no transfer can fail");
	}

	result = scenario->prepare(scenario->emul);
	if (result != 0) {
		posix_print_error_and_exit("The preparation of %s failed: %d\n", scenario->name, result);
	}
	printk("@ {\"event\":\"prepared\",\"value_micro\":%lld,\"state\":%u}\n", current_value(scenario),
	       scenario->state(scenario->emul));

	if (!detached) {
		i2c_fault_attach(scenario->emul, fail_number == NOT_GIVEN ? I2C_FAULT_NONE : fail_number,
				 report_transfer);
	}
	result = scenario->operate(scenario->emul);
	i2c_fault_detach(scenario->emul);
	printk("@ {\"event\":\"operated\",\"result\":%d,\"value_micro\":%lld,\"state\":%u}\n", result,
	       current_value(scenario), scenario->state(scenario->emul));
	nsi_exit(0);
}
