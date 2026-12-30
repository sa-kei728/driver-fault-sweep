/* Runs one scenario or one normal check, and writes what happened. docs/interfaces/program.md describes the options and the output. */

#include <stdint.h>
#include <string.h>

#include <zephyr/arch/posix/posix_trace.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>
#include <zephyr/version.h>

#include "cmdline.h"
#include "i2c_fault.h"
#include "nsi_main.h"
#include "posix_native_task.h"
#include "scenario.h"

#define EXIT_USAGE 2
/* What native_sim stores for a number that was not given. */
#define NOT_GIVEN  INT32_MAX

static const struct part *const parts[] = {&p3t1755_part, &adt7420_part, &sb_tsi_part};

static char *scenario_name;
static int fail_number;
static int value_number;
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
		 .descript = "The scenario or the normal check to run"},
		{.option = "fail",
		 .name = "number",
		 .type = 'i',
		 .dest = &fail_number,
		 .descript = "Fail this transfer of the operation, counted from 1"},
		{.option = "value",
		 .name = "number",
		 .type = 'i',
		 .dest = &value_number,
		 .descript = "Read this value of the normal check, counted from 1"},
		{.is_switch = true,
		 .option = "detached",
		 .type = 'b',
		 .dest = &detached,
		 .descript = "Neither record nor fail transfers"},
		{.is_switch = true,
		 .option = "list",
		 .type = 'b',
		 .dest = &list,
		 .descript = "List the scenarios and the normal checks, and run none"},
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

static void list_scenario(const struct scenario *scenario)
{
	printk("@ {\"event\":\"scenario\",\"name\":\"%s\",\"device\":\"%s\",\"expected_micro\":%lld,"
	       "\"restores_state\":%s,\"checked_micro\":%lld}\n",
	       scenario->name, scenario->emul->dev->name, scenario->expected_micro,
	       scenario->restores_state ? "true" : "false", scenario->checked_micro);
}

static void list_check(const struct normal_check *check)
{
	printk("@ {\"event\":\"normal_check\",\"name\":\"%s\",\"device\":\"%s\",\"step_micro\":%lld,"
	       "\"values_micro\":[",
	       check->name, check->emul->dev->name, check->step_micro);
	for (size_t i = 0; i < check->value_count; i++) {
		printk("%s%lld", i == 0 ? "" : ",", check->values_micro[i]);
	}
	printk("]}\n");
}

static void list_parts(void)
{
	printk("@ {\"event\":\"built\",\"zephyr\":\"%s\",\"board\":\"%s\"}\n", KERNEL_VERSION_STRING,
	       CONFIG_BOARD_TARGET);
	for (size_t i = 0; i < ARRAY_SIZE(parts); i++) {
		for (size_t j = 0; j < parts[i]->scenario_count; j++) {
			list_scenario(&parts[i]->scenarios[j]);
		}
		for (size_t j = 0; j < parts[i]->check_count; j++) {
			list_check(&parts[i]->checks[j]);
		}
	}
}

static const struct scenario *find_scenario(void)
{
	for (size_t i = 0; i < ARRAY_SIZE(parts); i++) {
		for (size_t j = 0; j < parts[i]->scenario_count; j++) {
			if (strcmp(parts[i]->scenarios[j].name, scenario_name) == 0) {
				return &parts[i]->scenarios[j];
			}
		}
	}
	return NULL;
}

static const struct normal_check *find_check(void)
{
	for (size_t i = 0; i < ARRAY_SIZE(parts); i++) {
		for (size_t j = 0; j < parts[i]->check_count; j++) {
			if (strcmp(parts[i]->checks[j].name, scenario_name) == 0) {
				return &parts[i]->checks[j];
			}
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

/* What an application does next. No transfer fails any more, so a driver that has recovered works here. */
static void go_on(const struct scenario *scenario, int operated)
{
	int result;

	if (scenario->restores_state && operated != 0) {
		result = scenario->operate(scenario->emul);
		printk("@ {\"event\":\"retried\",\"result\":%d,\"state\":%u}\n", result,
		       scenario->state(scenario->emul));
	}
	result = scenario->check(scenario->emul);
	printk("@ {\"event\":\"checked\",\"result\":%d,\"value_micro\":%lld}\n", result, current_value(scenario));
}

static void run_scenario(const struct scenario *scenario)
{
	int64_t started;
	int64_t duration;
	int result;

	if (value_number != NOT_GIVEN) {
		stop_for_usage("Only a normal check has values to choose from");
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
	started = k_uptime_get();
	result = scenario->operate(scenario->emul);
	duration = k_uptime_get() - started;
	i2c_fault_detach(scenario->emul);
	printk("@ {\"event\":\"operated\",\"result\":%d,\"duration_ms\":%lld,\"value_micro\":%lld,\"state\":%u}\n",
	       result, duration, current_value(scenario), scenario->state(scenario->emul));
	go_on(scenario, result);
}

static void run_check(const struct normal_check *check)
{
	int64_t micro;
	int result;

	if (detached || fail_number != NOT_GIVEN) {
		stop_for_usage("A normal check neither records nor fails transfers");
	}
	if (value_number < 1 || value_number > check->value_count) {
		stop_for_usage("The normal check has no such value");
	}

	micro = check->values_micro[value_number - 1];
	result = check->set(check->emul, micro);
	if (result != 0) {
		posix_print_error_and_exit("The emulator does not take the value: %d\n", result);
	}
	/* Before the driver runs, so that a driver that hangs or crashes differs from an emulator that refuses. */
	printk("@ {\"event\":\"value_set\",\"value_micro\":%lld}\n", micro);
	result = check->read(check->emul, &micro);
	printk("@ {\"event\":\"value_read\",\"result\":%d,\"value_micro\":%lld}\n", result, micro);
}

int main(void)
{
	const struct scenario *scenario;
	const struct normal_check *check;

	if (list) {
		list_parts();
		nsi_exit(0);
	}
	if (scenario_name == NULL) {
		stop_for_usage("--scenario is missing");
	}
	scenario = find_scenario();
	check = find_check();
	if (scenario != NULL) {
		run_scenario(scenario);
	} else if (check != NULL) {
		run_check(check);
	} else {
		stop_for_usage("There is no such scenario");
	}
	nsi_exit(0);
}
