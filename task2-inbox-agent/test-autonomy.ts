
import {
    updateAutonomy,
    isAutonomyEnabled
  } from "./src/services/autonomy-service.js";
  
import { sendAutonomousEmail } from "./src/services/email-service.js";
  async function test() {
    const category = "autonomy_test";
  
    try {
      for (let i = 1; i <= 20; i++) {
        await updateAutonomy(category, true);
      }
  
      const enabled = await isAutonomyEnabled(category);
  
      console.log("After 20 unchanged replies:", enabled);
  
      await updateAutonomy(category, false);
  
      const reset = await isAutonomyEnabled(category);
  
      console.log("After an edited reply:", reset);
      const safetyResult = await sendAutonomousEmail("grounding-test-001");

      console.log("Autonomous sending safety switch:", safetyResult);
    } finally {
      const { db } = await import("./src/database/connection.js");
      await db.execute(
        "DELETE FROM autonomy_rules WHERE category = ?",
        [category]
      );
      await db.end();
    }
  }
  
  test().catch(console.error);
  