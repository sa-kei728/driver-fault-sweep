/* How far a part was with a conversion when the driver read the value. Only a part that measures when it is told to. */

#ifndef CONVERSION_H_
#define CONVERSION_H_

#include <stdint.h>

enum conversion_state {
	/* The part measures by itself, the driver has not read the value, or the emulator does not know. */
	CONVERSION_UNKNOWN,
	/* No conversion has started since the part got the value to measure. */
	CONVERSION_NONE,
	CONVERSION_RUNNING,
	/* It ended without a result, because the driver wrote to the register that starts it. */
	CONVERSION_STOPPED,
	CONVERSION_FINISHED,
};

struct conversion {
	enum conversion_state state;
	/* From the start of the conversion to the read. Without a meaning when none has started. */
	int64_t after_us;
	uint32_t needs_us;
};

#endif /* CONVERSION_H_ */
