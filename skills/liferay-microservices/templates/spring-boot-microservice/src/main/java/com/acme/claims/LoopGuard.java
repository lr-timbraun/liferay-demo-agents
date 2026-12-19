package com.acme.claims;

import java.util.HashSet;
import java.util.Objects;
import java.util.Set;

import org.json.JSONObject;

/**
 * Keeps a handler from triggering itself again (MICROSERVICE_GUIDE.md, "Callback rules"): every
 * update of an entry fires onAfterUpdate, and every write to an entry under a workflow starts a
 * new workflow run.
 */
public final class LoopGuard {

	/**
	 * The fields of wanted whose value differs from the entry's values: write only those, and
	 * nothing when the result is empty.
	 */
	public static JSONObject changes(JSONObject values, JSONObject wanted) {
		JSONObject changes = new JSONObject();

		for (String key : wanted.keySet()) {
			if (!Objects.equals(_value(values.opt(key)), wanted.get(key))) {
				changes.put(key, wanted.get(key));
			}
		}

		return changes;
	}

	/**
	 * True for an onAfterUpdate that changed nothing but the fields the handler writes itself (the
	 * update its own write caused). A user's edit of any other field runs the handler again.
	 */
	public static boolean ownUpdate(JSONObject payload, Set<String> written) {
		if (!"onAfterUpdate".equals(payload.optString("objectActionTriggerKey"))) {
			return false;
		}

		JSONObject original = payload.optJSONObject(
			"originalObjectEntry", new JSONObject()
		).optJSONObject(
			"values"
		);

		if (original == null) {
			return false;
		}

		JSONObject values = payload.getJSONObject(
			"objectEntry"
		).getJSONObject(
			"values"
		);

		Set<String> keys = new HashSet<>(values.keySet());

		keys.addAll(original.keySet());

		for (String key : keys) {
			if (!Objects.equals(
					_value(values.opt(key)), _value(original.opt(key))) &&
				!written.contains(key)) {

				return false;
			}
		}

		return true;
	}

	private static Object _value(Object value) {

		// A picklist value is compared and written by its key

		if ((value instanceof JSONObject) && ((JSONObject)value).has("key")) {
			return ((JSONObject)value).get("key");
		}

		return value;
	}

	private LoopGuard() {
	}

}
