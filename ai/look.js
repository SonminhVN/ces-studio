let wasm_bindgen = (function(exports) {
    let script_src;
    if (typeof document !== 'undefined' && document.currentScript !== null) {
        script_src = new URL(document.currentScript.src, location.href).toString();
    }

    class Hand {
        __destroy_into_raw() {
            const ptr = this.__wbg_ptr;
            this.__wbg_ptr = 0;
            HandFinalization.unregister(this);
            return ptr;
        }
        free() {
            const ptr = this.__destroy_into_raw();
            wasm.__wbg_hand_free(ptr, 0);
        }
        /**
         * Bắt đầu một ảnh cỡ w x h; tune: để chỉnh (bản nhỏ là đủ).
         * @param {number} w
         * @param {number} h
         * @param {boolean} tune
         */
        begin(w, h, tune) {
            wasm.hand_begin(this.__wbg_ptr, w, h, tune);
        }
        /**
         * Đồ nghề để chấm ảnh.
         * @param {Uint8Array | number[]} people
         * @param {Uint8Array | number[]} face
         * @param {Uint8Array | number[]} pose
         */
        kit_look(people, face, pose) {
            let ptr0, len0, ptr1, len1, ptr2, len2;
            try {
                ptr0 = passArray8ToWasm0(people, wasm.__wbindgen_malloc);
                len0 = WASM_VECTOR_LEN;
                ptr1 = passArray8ToWasm0(face, wasm.__wbindgen_malloc);
                len1 = WASM_VECTOR_LEN;
                ptr2 = passArray8ToWasm0(pose, wasm.__wbindgen_malloc);
                len2 = WASM_VECTOR_LEN;
            } catch (e) {
                if (ptr2) { wasm.__wbindgen_free(ptr2, len2 * 1, 1); }
                if (ptr1) { wasm.__wbindgen_free(ptr1, len1 * 1, 1); }
                if (ptr0) { wasm.__wbindgen_free(ptr0, len0 * 1, 1); }
                throw e;
            }
            const ret = wasm.hand_kit_look(this.__wbg_ptr, ptr0, len0, ptr1, len1, ptr2, len2);
            if (ret[1]) {
                throw takeFromExternrefTable0(ret[0]);
            }
        }
        /**
         * Đồ nghề để chỉnh sáng.
         * @param {Uint8Array | number[]} face
         * @param {Uint8Array | number[]} scene
         * @param {Uint8Array | number[]} taste
         */
        kit_tone(face, scene, taste) {
            let ptr0, len0, ptr1, len1, ptr2, len2;
            try {
                ptr0 = passArray8ToWasm0(face, wasm.__wbindgen_malloc);
                len0 = WASM_VECTOR_LEN;
                ptr1 = passArray8ToWasm0(scene, wasm.__wbindgen_malloc);
                len1 = WASM_VECTOR_LEN;
                ptr2 = passArray8ToWasm0(taste, wasm.__wbindgen_malloc);
                len2 = WASM_VECTOR_LEN;
            } catch (e) {
                if (ptr2) { wasm.__wbindgen_free(ptr2, len2 * 1, 1); }
                if (ptr1) { wasm.__wbindgen_free(ptr1, len1 * 1, 1); }
                if (ptr0) { wasm.__wbindgen_free(ptr0, len0 * 1, 1); }
                throw e;
            }
            const ret = wasm.hand_kit_tone(this.__wbg_ptr, ptr0, len0, ptr1, len1, ptr2, len2);
            if (ret[1]) {
                throw takeFromExternrefTable0(ret[0]);
            }
        }
        /**
         * Đã đủ dòng: chấm điểm. -> Report::pack
         * @returns {Float32Array}
         */
        look() {
            const ret = wasm.hand_look(this.__wbg_ptr);
            if (ret[3]) {
                throw takeFromExternrefTable0(ret[2]);
            }
            var v1 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
            wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
            return v1;
        }
        constructor() {
            const ret = wasm.hand_new();
            this.__wbg_ptr = ret;
            HandFinalization.register(this, this.__wbg_ptr, this);
            return this;
        }
        /**
         * Các dòng kế tiếp của ảnh, RGBA.
         * @param {Uint8Array | number[]} rgba
         */
        rows(rgba) {
            const ptr0 = passArray8ToWasm0(rgba, wasm.__wbindgen_malloc);
            const len0 = WASM_VECTOR_LEN;
            wasm.hand_rows(this.__wbg_ptr, ptr0, len0);
        }
        /**
         * Đã đủ dòng: tính thiết lập mới. how: 1 Auto Tone, 2 Auto màu. edit và kết quả: Edit::pack
         * @param {Float32Array | number[]} edit
         * @param {number} how
         * @returns {Float32Array}
         */
        tune(edit, how) {
            const val2 = +how;
            const ptr0 = passArrayF32ToWasm0(edit, wasm.__wbindgen_malloc);
            const len0 = WASM_VECTOR_LEN;
            const ret = wasm.hand_tune(this.__wbg_ptr, ptr0, len0, val2);
            if (ret[3]) {
                throw takeFromExternrefTable0(ret[2]);
            }
            var v3 = getArrayF32FromWasm0(ret[0], ret[1]).slice();
            wasm.__wbindgen_free(ret[0], ret[1] * 4, 4);
            return v3;
        }
    }
    if (Symbol.dispose) Hand.prototype[Symbol.dispose] = Hand.prototype.free;
    exports.Hand = Hand;
    function __wbg_get_imports() {
        const import0 = {
            __proto__: null,
            __wbg___wbindgen_throw_4c88d8bf264fd984: function(arg0, arg1) {
                throw new Error(getStringFromWasm0(arg0, arg1));
            },
            __wbindgen_generic_0000000000000001: function(arg0, arg1) {
                // Cast intrinsic for `Ref(String) -> Externref`.
                const ret = getStringFromWasm0(arg0, arg1);
                return ret;
            },
            __wbindgen_init_externref_table: function() {
                const table = wasm.__wbindgen_externrefs;
                table.set(0, undefined);
                table.set(1024, undefined);
                table.set(1025, null);
                table.set(1026, true);
                table.set(1027, false);
            },
        };
        return {
            __proto__: null,
            "./ces_worker_bg.js": import0,
        };
    }

    const HandFinalization = (typeof FinalizationRegistry === 'undefined')
        ? { register: () => {}, unregister: () => {} }
        : new FinalizationRegistry(ptr => wasm.__wbg_hand_free(ptr, 1));

    function getArrayF32FromWasm0(ptr, len) {
        ptr = ptr >>> 0;
        return getFloat32ArrayMemory0().subarray(ptr / 4, ptr / 4 + len);
    }

    let cachedFloat32ArrayMemory0 = null;
    function getFloat32ArrayMemory0() {
        if (cachedFloat32ArrayMemory0 === null || cachedFloat32ArrayMemory0.byteLength === 0) {
            cachedFloat32ArrayMemory0 = new Float32Array(wasm.memory.buffer);
        }
        return cachedFloat32ArrayMemory0;
    }

    function getStringFromWasm0(ptr, len) {
        ptr = ptr >>> 0;
        return decodeText(getUint8ArrayMemory0().subarray(ptr, ptr + len));
    }

    let cachedUint8ArrayMemory0 = null;
    function getUint8ArrayMemory0() {
        if (cachedUint8ArrayMemory0 === null || cachedUint8ArrayMemory0.byteLength === 0) {
            cachedUint8ArrayMemory0 = new Uint8Array(wasm.memory.buffer);
        }
        return cachedUint8ArrayMemory0;
    }

    function passArray8ToWasm0(arg, malloc) {
        const ptr = malloc(arg.length * 1, 1) >>> 0;
        getUint8ArrayMemory0().set(arg, ptr / 1);
        WASM_VECTOR_LEN = arg.length;
        return ptr;
    }

    function passArrayF32ToWasm0(arg, malloc) {
        const ptr = malloc(arg.length * 4, 4) >>> 0;
        getFloat32ArrayMemory0().set(arg, ptr / 4);
        WASM_VECTOR_LEN = arg.length;
        return ptr;
    }

    function takeFromExternrefTable0(idx) {
        const value = wasm.__wbindgen_externrefs.get(idx);
        wasm.__externref_table_dealloc(idx);
        return value;
    }

    let cachedTextDecoder = new TextDecoder('utf-8', { ignoreBOM: true });
    cachedTextDecoder.decode();
    function decodeText(bytes) {
        return cachedTextDecoder.decode(bytes);
    }

    let WASM_VECTOR_LEN = 0;

    let wasmModule, wasmInstance, wasm;
    function __wbg_finalize_init(instance, module) {
        wasmInstance = instance;
        wasm = instance.exports;
        wasmModule = module;
        cachedFloat32ArrayMemory0 = null;
        cachedUint8ArrayMemory0 = null;
        wasm.__wbindgen_start();
        return wasm;
    }

    async function __wbg_load(module, imports) {
        if (typeof Response === 'function' && module instanceof Response) {
            if (!module.ok) {
                throw new Error(`failed to fetch Wasm: ${module.status} ${module.statusText} fetching '${module.url}'`);
            }

            if (typeof WebAssembly.instantiateStreaming === 'function') {
                try {
                    return await WebAssembly.instantiateStreaming(module, imports);
                } catch (e) {
                    const validResponse = expectedResponseType(module.type);

                    if (validResponse && module.headers.get('Content-Type') !== 'application/wasm') {
                        console.warn("`WebAssembly.instantiateStreaming` failed because your server does not serve Wasm with `application/wasm` MIME type. Falling back to `WebAssembly.instantiate` which is slower. Original error:\n", e);

                    } else { throw e; }
                }
            }

            const bytes = await module.arrayBuffer();
            return await WebAssembly.instantiate(bytes, imports);
        } else {
            const instance = await WebAssembly.instantiate(module, imports);

            if (instance instanceof WebAssembly.Instance) {
                return { instance, module };
            } else {
                return instance;
            }
        }

        function expectedResponseType(type) {
            switch (type) {
                case 'basic': case 'cors': case 'default': return true;
            }
            return false;
        }
    }

    function initSync(module) {
        if (wasm !== undefined) return wasm;


        if (module !== undefined) {
            if (Object.getPrototypeOf(module) === Object.prototype) {
                ({module} = module)
            } else {
                console.warn('using deprecated parameters for `initSync()`; pass a single object instead')
            }
        }

        const imports = __wbg_get_imports();
        if (!(module instanceof WebAssembly.Module)) {
            module = new WebAssembly.Module(module);
        }
        const instance = new WebAssembly.Instance(module, imports);
        return __wbg_finalize_init(instance, module);
    }

    let __wbg_init_promise;
    async function __wbg_init(module_or_path) {
        if (wasm !== undefined) return wasm;
        if (__wbg_init_promise === undefined) {
            __wbg_init_promise = __wbg_init_once(module_or_path);
            __wbg_init_promise.catch(() => { __wbg_init_promise = undefined; });
        }
        return __wbg_init_promise;
    }

    async function __wbg_init_once(module_or_path) {

        if (module_or_path !== undefined) {
            if (Object.getPrototypeOf(module_or_path) === Object.prototype) {
                ({module_or_path} = module_or_path)
            } else {
                console.warn('using deprecated parameters for the initialization function; pass a single object instead')
            }
        }

        if (module_or_path === undefined && script_src !== undefined) {
            module_or_path = script_src.replace(/\.js$/, "_bg.wasm");
        }
        const imports = __wbg_get_imports();

        if (typeof module_or_path === 'string' || (typeof Request === 'function' && module_or_path instanceof Request) || (typeof URL === 'function' && module_or_path instanceof URL)) {
            module_or_path = fetch(module_or_path);
        }

        const { instance, module } = await __wbg_load(await module_or_path, imports);

        return __wbg_finalize_init(instance, module);
    }

    return Object.assign(__wbg_init, { initSync }, exports);
})({ __proto__: null });
// Luồng phụ: phần sau của file này được dung.sh nối vào sau mã wasm-bindgen của crate ces_worker.
const STRIP = 256; // đọc ảnh theo từng dải bấy nhiêu dòng, không giữ cả ảnh lớn
const TURN = { // mã xoay EXIF -> ma trận, w và h là cỡ ảnh chưa xoay
  3: (w, h) => [-1, 0, 0, -1, w, h], 6: (w, h) => [0, 1, -1, 0, h, 0], 8: (w, h) => [0, -1, 1, 0, 0, w],
};
let hand;

/// Đưa ảnh vào wasm theo từng dải.
async function feed(blob, turn, tune) {
  const pic = await createImageBitmap(blob);
  const [w, h] = turn >= 5 ? [pic.height, pic.width] : [pic.width, pic.height];
  const m = (TURN[turn] || (() => [1, 0, 0, 1, 0, 0]))(pic.width, pic.height);
  const pen = new OffscreenCanvas(w, STRIP).getContext("2d", { willReadFrequently: true });
  hand.begin(w, h, tune);
  for (let y = 0; y < h; y += STRIP) {
    pen.setTransform(m[0], m[1], m[2], m[3], m[4], m[5] - y);
    pen.drawImage(pic, 0, 0);
    hand.rows(new Uint8Array(pen.getImageData(0, 0, w, Math.min(STRIP, h - y)).data.buffer));
  }
  pic.close();
}

const DO = {
  start: ({ wasm }) => { wasm_bindgen.initSync({ module: wasm }); hand = new wasm_bindgen.Hand(); },
  kit: ({ name, parts }) => hand["kit_" + name](...parts.map(p => new Uint8Array(p))),
  look: async ({ blob, turn }) => { await feed(blob, turn, false); return hand.look(); },
  tune: async ({ blob, turn, edit, how }) => { await feed(blob, turn, true); return hand.tune(edit, how); },
};

// Mỗi lúc một việc: các bước của một ảnh không được xen vào ảnh khác.
let line = Promise.resolve();
self.onmessage = ({ data }) => {
  line = line.then(async () => {
    try {
      const r = await DO[data.do](data);
      postMessage({ id: data.id, r }, r ? [r.buffer] : []);
    } catch (e) {
      postMessage({ id: data.id, bad: String(e) });
    }
  });
};
