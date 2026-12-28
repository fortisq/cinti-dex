mergeInto(LibraryManager.library, {
  DEX_PublishState: function (jsonPtr) {
    try {
      window.dexState = JSON.parse(UTF8ToString(jsonPtr));
    } catch (error) {
      window.dexState = { error: String(error) };
    }
  }
});