// Overte server entity script (attach as serverScripts, e.g. overte_script_inject(server=True)).
// Runs once on the domain's entity-script-server, with or without visitors. Every 2 s it
// writes {"heartbeat": <ms since epoch>} into the entity's userData, which makes it easy
// to see from outside that the script is alive. ES5 only.
(function () {
    var entityID = null;
    var timer = null;

    this.preload = function (id) {
        entityID = id;
        print("[server-heartbeat] started for " + id);
        timer = Script.setInterval(function () {
            Entities.editEntity(entityID, { userData: JSON.stringify({ heartbeat: Date.now() }) });
        }, 2000);
    };

    this.unload = function () {
        if (timer) {
            Script.clearInterval(timer);
        }
        print("[server-heartbeat] stopped");
    };
});
