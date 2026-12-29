/* The scenarios of the temperature sensor P3T1755. docs/requirements.md lists them. */

#include <errno.h>

#include <zephyr/device.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/util.h>

#include "p3t1755_emul.h"
#include "scenario.h"

/* The register of the device counts in steps of 0.0625 degrees Celsius. */
#define DEGREES(celsius) ((celsius) * 16)
#define MICRO(celsius)   ((int64_t)(celsius) * 1000000)

#define FIRST_TEMPERATURE  20
#define SECOND_TEMPERATURE 30

static const struct device *const oneshot = DEVICE_DT_GET(DT_ALIAS(p3t1755_oneshot));
static const struct emul *const oneshot_emul = EMUL_DT_GET(DT_ALIAS(p3t1755_oneshot));

static int oneshot_read(void)
{
	return sensor_sample_fetch(oneshot);
}

static int oneshot_resume(void)
{
	return pm_device_action_run(oneshot, PM_DEVICE_ACTION_RESUME);
}

static int oneshot_value(int64_t *micro)
{
	struct sensor_value value;
	int result = sensor_channel_get(oneshot, SENSOR_CHAN_AMBIENT_TEMP, &value);

	*micro = sensor_value_to_micro(&value);
	return result;
}

static uint32_t oneshot_state(void)
{
	return p3t1755_emul_get_config(oneshot_emul);
}

/* Reads once, so that an old value differs from the one that the operation should read. */
static int prepare_read(void)
{
	int64_t micro;
	int result;

	if (!device_is_ready(oneshot)) {
		return -ENODEV;
	}
	p3t1755_emul_set_temperature(oneshot_emul, DEGREES(FIRST_TEMPERATURE));
	result = oneshot_read();
	if (result == 0) {
		result = oneshot_value(&micro);
	}
	if (result == 0 && micro != MICRO(FIRST_TEMPERATURE)) {
		result = -EBADMSG;
	}
	p3t1755_emul_set_temperature(oneshot_emul, DEGREES(SECOND_TEMPERATURE));
	return result;
}

static int prepare_resume(void)
{
	int result = prepare_read();

	if (result == 0) {
		result = pm_device_action_run(oneshot, PM_DEVICE_ACTION_SUSPEND);
	}
	/*
	 * As if the device had lost its power. Otherwise the configuration already has the value that the
	 * driver writes, and nobody could see whether the write arrived.
	 */
	p3t1755_emul_set_config(oneshot_emul, 0);
	return result;
}

const struct scenario scenarios[] = {
	{"SC-2", EMUL_DT_GET(DT_ALIAS(p3t1755_oneshot)), prepare_read, oneshot_read, oneshot_value, oneshot_state},
	{"SC-4", EMUL_DT_GET(DT_ALIAS(p3t1755_oneshot)), prepare_resume, oneshot_resume, oneshot_value,
	 oneshot_state},
};
const size_t scenario_count = ARRAY_SIZE(scenarios);
