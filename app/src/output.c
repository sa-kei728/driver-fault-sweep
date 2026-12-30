#include "output.h"

#include <zephyr/arch/posix/posix_trace.h>
#include <zephyr/sys/printk.h>
#include <zephyr/version.h>

void output_bytes(const uint8_t *bytes, size_t length)
{
	printk("\"");
	for (size_t i = 0; i < length; i++) {
		printk("%02x", bytes[i]);
	}
	printk("\"");
}

static void output_area(const struct area *area, const uint8_t *bytes)
{
	printk("{\"address\":%zu,\"bytes\":", area->address);
	output_bytes(bytes, area->length);
	printk("}");
}

void output_state(const struct scenario *scenario)
{
	static uint8_t bytes[AREA_MAX];
	const struct settings *state = scenario->state;

	printk("[");
	for (size_t i = 0; i < state->area_count; i++) {
		int result = state->read(scenario->emul, &state->areas[i], bytes);

		if (result != 0) {
			posix_print_error_and_exit("The emulator does not give its state: %d\n", result);
		}
		printk("%s", i == 0 ? "" : ",");
		output_area(&state->areas[i], bytes);
	}
	printk("]");
}

static void output_micro(const struct scenario *scenario, int64_t micro)
{
	if (scenario->value == NULL) {
		printk("null");
	} else {
		printk("%lld", micro);
	}
}

void output_value(const struct scenario *scenario)
{
	int64_t micro = 0;

	if (scenario->value != NULL) {
		int result = scenario->value(scenario->emul, &micro);

		if (result != 0) {
			posix_print_error_and_exit("The driver gives no value: %d\n", result);
		}
	}
	output_micro(scenario, micro);
}

void output_data(const struct scenario *scenario)
{
	output_bytes(scenario->data, scenario->data_length);
}

void output_conversion(const struct emul *emul, get_conversion_t get_conversion)
{
	static const char *const names[] = {
		[CONVERSION_NONE] = "none",
		[CONVERSION_RUNNING] = "running",
		[CONVERSION_STOPPED] = "stopped",
		[CONVERSION_FINISHED] = "finished",
	};
	struct conversion conversion = {.state = CONVERSION_UNKNOWN};

	if (get_conversion != NULL) {
		get_conversion(emul, &conversion);
	}
	if (conversion.state == CONVERSION_UNKNOWN) {
		printk("null");
		return;
	}
	printk("{\"state\":\"%s\",\"after_us\":", names[conversion.state]);
	if (conversion.state == CONVERSION_NONE) {
		printk("null");
	} else {
		printk("%lld", conversion.after_us);
	}
	printk(",\"needs_us\":%u}", conversion.needs_us);
}

static void output_expected(const struct scenario *scenario)
{
	printk("\"expected_micro\":");
	output_micro(scenario, scenario->expected_micro);
	printk(",\"expected_state\":[");
	if (scenario->expected_area.length > 0) {
		output_area(&scenario->expected_area, scenario->expected_state);
	}
	printk("],\"expected_data\":");
	output_bytes(scenario->expected_data, scenario->expected_data == NULL ? 0 : scenario->data_length);
}

static void output_checked(const struct scenario *scenario)
{
	printk("\"checked_result\":%d,\"checked_micro\":", scenario->checked_result);
	output_micro(scenario, scenario->checked_micro);
	printk(",\"checked_data\":");
	output_bytes(scenario->checked_data, scenario->checked_data == NULL ? 0 : scenario->data_length);
}

static void output_scenario(const struct scenario *scenario)
{
	printk("@ {\"event\":\"scenario\",\"name\":\"%s\",\"device\":\"%s\",", scenario->name,
	       scenario->emul->dev->name);
	output_expected(scenario);
	printk(",\"restores_state\":%s,", scenario->restores_state ? "true" : "false");
	output_checked(scenario);
	printk("}\n");
}

static void output_check(const struct normal_check *check)
{
	printk("@ {\"event\":\"normal_check\",\"name\":\"%s\",\"device\":\"%s\",\"step_micro\":%lld,"
	       "\"values_micro\":[",
	       check->name, check->emul->dev->name, check->step_micro);
	for (size_t i = 0; i < check->value_count; i++) {
		printk("%s%lld", i == 0 ? "" : ",", check->values_micro[i]);
	}
	printk("],\"ranges\":[");
	for (size_t i = 0; i < check->range_count; i++) {
		printk("%s{\"offset\":%zu,\"length\":%zu}", i == 0 ? "" : ",", check->ranges[i].address,
		       check->ranges[i].length);
	}
	printk("]}\n");
}

void output_list(const struct part *const *parts, size_t count)
{
	printk("@ {\"event\":\"built\",\"zephyr\":\"%s\",\"board\":\"%s\",\"uninitialized\":\"%s\"}\n",
	       KERNEL_VERSION_STRING, CONFIG_BOARD_TARGET, UNINITIALIZED);
	for (size_t i = 0; i < count; i++) {
		for (size_t j = 0; j < parts[i]->scenario_count; j++) {
			output_scenario(&parts[i]->scenarios[j]);
		}
		for (size_t j = 0; j < parts[i]->check_count; j++) {
			output_check(&parts[i]->checks[j]);
		}
	}
}
