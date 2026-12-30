/* Runs one scenario or one normal check, and writes what happened. docs/interfaces/program.md describes the options and the output. */

#include <stdint.h>
#include <string.h>

#include <zephyr/arch/posix/posix_trace.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "cmdline.h"
#include "i2c_fault.h"
#include "memory.h"
#include "nsi_main.h"
#include "output.h"
#include "posix_native_task.h"
#include "scenario.h"
#include "temperature.h"

#define EXIT_USAGE 2
/* What native_sim stores for a number that was not given. */
#define NOT_GIVEN  INT32_MAX

static const struct part *const parts[] = {&p3t1755_part, &adt7420_part, &sb_tsi_part, &mcp7940n_part, &at24_part};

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
		 .descript = "Try this value or range of the normal check, counted from 1"},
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

static void report_transfer(const struct i2c_fault_transfer *transfer)
{
	printk("@ {\"event\":\"transfer\",\"number\":%d,\"address\":%d,\"direction\":\"%s\",\"first_byte\":%d,"
	       "\"length\":%u,\"result\":%d}\n",
	       transfer->number, transfer->address, transfer->read ? "read" : "write", transfer->first_byte,
	       transfer->length, transfer->result);
}

/* What the driver has given to the application, and what it has done to the device. */
static void report_effect(const struct scenario *scenario)
{
	printk("\"value_micro\":");
	output_value(scenario);
	printk(",\"data\":");
	output_data(scenario);
	printk(",\"state\":");
	output_state(scenario);
	printk(",\"conversion\":");
	output_conversion(scenario->emul, scenario->conversion);
	printk("}\n");
}

/* What an application does next. No transfer fails any more, so a driver that has recovered works here. */
static void go_on(const struct scenario *scenario, int operated)
{
	int result;

	if (scenario->restores_state && operated != 0) {
		result = scenario->operate(scenario->emul);
		printk("@ {\"event\":\"retried\",\"result\":%d,\"state\":", result);
		output_state(scenario);
		printk("}\n");
	}
	result = scenario->check(scenario->emul);
	printk("@ {\"event\":\"checked\",\"result\":%d,", result);
	report_effect(scenario);
}

static void run_scenario(const struct scenario *scenario)
{
	int64_t started;
	int64_t ticks;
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
	printk("@ {\"event\":\"prepared\",");
	report_effect(scenario);

	if (!detached) {
		i2c_fault_attach(scenario->emul, fail_number == NOT_GIVEN ? I2C_FAULT_NONE : fail_number,
				 report_transfer);
	}
	started = k_uptime_ticks();
	result = scenario->operate(scenario->emul);
	ticks = k_uptime_ticks() - started;
	i2c_fault_detach(scenario->emul);
	printk("@ {\"event\":\"operated\",\"result\":%d,\"duration_ms\":%llu,", result,
	       k_ticks_to_ms_floor64(ticks));
	report_effect(scenario);
	go_on(scenario, result);
}

/* Another value is there before, because a driver that only reads what is left in the device would pass otherwise. */
static int give_value(const struct normal_check *check, int64_t before, int64_t micro)
{
	int result = check->leave == NULL ? check->set(check->emul, before) : check->leave(check->emul, before);

	return result == 0 ? check->set(check->emul, micro) : result;
}

static void check_value(const struct normal_check *check, size_t index)
{
	int64_t micro = check->values_micro[index];
	int64_t before = micro == THIRD_TEMPERATURE ? FIRST_TEMPERATURE : THIRD_TEMPERATURE;
	int result = give_value(check, before, micro);

	if (result != 0) {
		posix_print_error_and_exit("The emulator does not take the value: %d\n", result);
	}
	/* Before the driver runs, so that a driver that hangs or crashes differs from an emulator that refuses. */
	printk("@ {\"event\":\"value_set\",\"value_micro\":%lld,\"before_micro\":%lld,\"data\":\"\"}\n", micro, before);
	result = check->read(check->emul, &micro);
	printk("@ {\"event\":\"value_read\",\"result\":%d,\"value_micro\":%lld,\"data\":\"\"", result, micro);
	printk(",\"conversion\":");
	output_conversion(check->emul, check->conversion);
	printk("}\n");
}

static void check_range(const struct normal_check *check, const struct area *range)
{
	static uint8_t bytes[AREA_MAX];
	int result = memory_prepare_range(check->emul, check->memory, range, bytes);

	if (result != 0) {
		posix_print_error_and_exit("The emulator does not take the bytes: %d\n", result);
	}
	printk("@ {\"event\":\"value_set\",\"value_micro\":null,\"before_micro\":null,\"data\":");
	output_bytes(bytes, range->length);
	printk("}\n");
	result = memory_write_and_read(check->emul, check->memory, range, bytes);
	printk("@ {\"event\":\"value_read\",\"result\":%d,\"value_micro\":null,\"data\":", result);
	output_bytes(bytes, range->length);
	printk(",\"conversion\":null}\n");
}

static void run_check(const struct normal_check *check)
{
	if (detached || fail_number != NOT_GIVEN) {
		stop_for_usage("A normal check neither records nor fails transfers");
	}
	/* A check has either values or ranges. */
	if (value_number < 1 || value_number > check->value_count + check->range_count) {
		stop_for_usage("The normal check has no such value");
	}
	if (check->memory == NULL) {
		check_value(check, value_number - 1);
	} else {
		check_range(check, &check->ranges[value_number - 1]);
	}
}

int main(void)
{
	const struct scenario *scenario;
	const struct normal_check *check;

	if (list) {
		output_list(parts, ARRAY_SIZE(parts));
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
