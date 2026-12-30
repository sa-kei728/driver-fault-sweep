/* The temperature sensor SB-TSI. docs/requirements.md lists its scenario and its normal checks. */

#include <zephyr/sys/util.h>

#include "scenario.h"
#include "temperature.h"

#define SB_TSI EMUL_DT_GET(DT_NODELABEL(sb_tsi))
#define STEP_MICRO 125000
/* The highest value of its two registers. The driver knows no negative temperature. */
#define HIGHEST    MICRO(255.875)
/*
 * The device has one register for the whole degrees and one for the fraction. Both have to differ between the two
 * temperatures. Otherwise nobody could see whether the driver mixes the one with the other.
 */
#define FIRST      MICRO(20.75)
#define SECOND     MICRO(30.25)

static int set_temperature(const struct emul *emul, int64_t micro)
{
	static const struct temperature_range range = {.lowest = 0, .highest = HIGHEST, .step = STEP_MICRO};

	return temperature_set_channel(emul, micro, &range);
}

/* The driver changes no setting of the device. */
static uint32_t no_settings(const struct emul *emul)
{
	ARG_UNUSED(emul);
	return 0;
}

static int prepare(const struct emul *emul)
{
	return temperature_prepare(emul, set_temperature, FIRST, SECOND);
}

static int check(const struct emul *emul)
{
	return temperature_check(emul, set_temperature);
}

static const struct scenario scenarios[] = {
	{
		.name = "SC-8",
		.emul = SB_TSI,
		.prepare = prepare,
		.operate = temperature_fetch,
		.value = temperature_value,
		.state = no_settings,
		.expected_micro = SECOND,
		.restores_state = false,
		.check = check,
		.checked_micro = THIRD_TEMPERATURE,
	},
};

/* Both ends of the range, and a fraction. */
static const int64_t values[] = {0, MICRO(25.5), HIGHEST};

static const struct normal_check checks[] = {
	{
		.name = "NC-3",
		.emul = SB_TSI,
		.step_micro = STEP_MICRO,
		.values_micro = values,
		.value_count = ARRAY_SIZE(values),
		.set = set_temperature,
		.read = temperature_read,
	},
};

const struct part sb_tsi_part = {
	.scenarios = scenarios,
	.scenario_count = ARRAY_SIZE(scenarios),
	.checks = checks,
	.check_count = ARRAY_SIZE(checks),
};
