package
{
   import flash.display.Loader;
   import flash.display.Sprite;
   import flash.display.StageScaleMode;
   import flash.events.Event;
   import flash.events.TimerEvent;
   import flash.media.SoundTransform;
   import flash.net.URLRequest;
   import flash.utils.Timer;
   import flash.utils.describeType;

   /**
    * Banco de pruebas de los poderes de Crash Pollito.
    *
    * Carga directamente el mundo (c36.07.swf), lo inicializa igual que hace el
    * menu (init) y dispara cada animacion de poder con gotoAndPlay(1), tal y
    * como hace el juego al recoger un poder. Despues lee el frame actual de
    * cada clip:
    *
    *   - con el parche (sin stop() en el frame 1) el clip avanza hasta el
    *     frame disparador -> currentFrame > 1
    *   - sin el parche el clip se queda congelado en el frame 1 -> currentFrame == 1
    */
   public class TestPoder extends Sprite
   {
      private static const PODERES:Array = ["bola", "motonieve", "pinguinos", "santa", "ice", "zodiaco"];

      private var loader:Loader = new Loader();
      private var mundo:Object = null;
      private var poderes:Array = [];
      private var ticks:int = 0;

      public function TestPoder()
      {
         addEventListener(Event.ADDED_TO_STAGE, onAdded);
         addChild(loader);
         loader.contentLoaderInfo.addEventListener(Event.COMPLETE, onMundoCargado);
         var params:Object = loader.loaderInfo.parameters;
         var archivo:String = params["w"] ? String(params["w"]) : "c36.07.swf";
         var lista:String = params["p"] ? String(params["p"]) : "";
         poderes = lista == "carga" ? [] : (lista.length > 0 ? lista.split(",") : PODERES);
         trace("TEST_MUNDO_FILE=" + archivo + " poderes=" + poderes.join("|"));
         loader.load(new URLRequest(archivo));
      }

      private function onAdded(e:Event):void
      {
         stage.scaleMode = StageScaleMode.SHOW_ALL;
      }

      private function onMundoCargado(e:Event):void
      {
         trace("TEST_MUNDO_CARGADO");
         mundo = loader.content;
         trace("TEST_MUNDO=" + mundo);
         try
         {
            mundo["init"](null, new SoundTransform(1), new SoundTransform(1), null);
            trace("TEST_INIT_OK");
         }
         catch (err:Error)
         {
            trace("TEST_INIT_ERR=" + err + " | " + err.message);
         }
         var anim:Object = null;
         try
         {
            anim = mundo["especialesAnim2"];
         }
         catch (err2:Error)
         {
            trace("TEST_ANIM_ERR=" + err2);
         }
         trace("TEST_ANIM=" + anim);
         if (anim == null)
         {
            trace("TEST_ERROR sin especialesAnim2");
            return;
         }
         if (poderes.length == 0)
         {
            trace("TEST_SOLO_CARGA");
            try
            {
               mundo["tiroInicial"]();
               trace("TEST_TIRO_INICIAL_OK");
            }
            catch (errT:Error)
            {
               trace("TEST_TIRO_INICIAL_ERR=" + errT);
            }
            var tc:Timer = new Timer(700, 6);
            tc.addEventListener(TimerEvent.TIMER, onSoloCarga);
            tc.start();
            return;
         }
         for (var i:int = 0; i < poderes.length; i++)
         {
            var nombre:String = poderes[i];
            var clip:Object = anim[nombre];
            if (clip == null)
            {
               trace("TEST_PODER_" + nombre + "_AUSENTE");
               continue;
            }
            try
            {
               var desc:String = describeType(clip).toString();
               var clase:String = "?";
               var m:RegExp = /@class="([^"]+)"/;
               var r:Array = m.exec(desc);
               if (r != null)
               {
                  clase = String(r[1]);
               }
               trace("TEST_CLASE_" + nombre + "=" + clase);
            }
            catch (errC:Error)
            {
               trace("TEST_CLASE_ERR_" + nombre + "=" + errC);
            }
            clip.gotoAndPlay(1);
            trace("TEST_LANZADO_" + nombre);
         }
         var t:Timer = new Timer(600, 1);
         t.addEventListener(TimerEvent.TIMER, onFase1);
         t.start();
      }

      private function onSoloCarga(e:TimerEvent):void
      {
         ticks++;
         var anim:Object = mundo["especialesAnim2"];
         var c:* = "?";
         var u:* = "?";
         try { c = mundo["continue"]; } catch (e1:Error) {}
         try { u = mundo["_-3L"]; } catch (e2:Error) {}
         var oyente:String = "?";
         try { oyente = String(mundo["nave"].hasEventListener("enterFrame")); } catch (e3:Error) {}
         trace("TEST_ESTADO t=" + ticks + " continue=" + c + " umbral=" + u + " naveEnterFrame=" + oyente);
         if (ticks == 2)
         {
            try { mundo["jugar"](); trace("TEST_JUGAR_OK"); }
            catch (e4:Error) { trace("TEST_JUGAR_ERR=" + e4); }
         }
         if (ticks >= 6)
         {
            try
            {
               for (var i:int = 0; i < anim.numChildren; i++)
               {
                  var ch:Object = anim.getChildAt(i);
                  trace("TEST_CARGA_" + ch.name + " frame=" + ch.currentFrame + " vis=" + ch.visible);
               }
            }
            catch (err:Error)
            {
               trace("TEST_CARGA_ERR=" + err);
            }
            trace("TEST_FIN");
         }
      }

      private function onFase1(e:TimerEvent):void
      {
         var anim:Object = mundo["especialesAnim2"];
         for (var i:int = 0; i < poderes.length; i++)
         {
            var nombre:String = poderes[i];
            var clip:Object = anim[nombre];
            if (clip == null)
            {
               continue;
            }
            trace("TEST_F1_" + nombre + "=" + clip.currentFrame);
         }
         for (var j:int = 0; j < poderes.length; j++)
         {
            var n2:String = poderes[j];
            var c2:Object = anim[n2];
            if (c2 != null)
            {
               c2.gotoAndPlay(1);
            }
         }
         trace("TEST_REENTRADA");
         var t2:Timer = new Timer(800, 1);
         t2.addEventListener(TimerEvent.TIMER, onLeerFrames);
         t2.start();
      }

      private function onLeerFrames(e:TimerEvent):void
      {
         var anim:Object = mundo["especialesAnim2"];
         for (var i:int = 0; i < poderes.length; i++)
         {
            var nombre:String = poderes[i];
            var clip:Object = anim[nombre];
            if (clip == null)
            {
               continue;
            }
            trace("TEST_FRAME_" + nombre + "=" + clip.currentFrame);         }
         try
         {
            trace("TEST_NAV_VISIBLE=" + mundo["nave"].visible);
         }
         catch (err:Error)
         {
            trace("TEST_NAV_ERROR=" + err);
         }
         trace("TEST_FIN");
      }
   }
}
